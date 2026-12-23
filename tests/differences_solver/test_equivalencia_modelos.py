"""Equivalencia del modelo común y auditoría independiente por eventos.

No se sustituyen el backend ni las estrategias. Los wrappers solo observan
el contexto, objetivo y status de la llamada pública real a solve.
"""

from contextlib import ExitStack
from decimal import Decimal as D
from itertools import product
import unittest
from unittest.mock import patch

from ortools.linear_solver import pywraplp

from common.price import Price
from auditoria_soluciones import comprobar_contabilidad
from lp_model.differences_solver import DifferencesSolver
from lp_model.full_differences_solver import FullDifferencesSolver, FullModelContext
from lp_model.differences_solver_estrategias import EstrategiaCustom
from lp_model.differences_solver_estrategias import EstrategiaMaximizarAcierto
from lp_model.differences_solver_estrategias import EstrategiaMaximinFallo
from lp_model.posiciones import CompraPasada, VentaPasada


MODELOS = (DifferencesSolver, FullDifferencesSolver)
SPREAD = D('0.00012')
POINT = D('0.00001')
STEP = D('0.01')
TOL = 1e-6
LOT_TOL = 1e-8


def precio(bid, spread=SPREAD):
    bid = D(str(bid))
    return Price(bid=bid, ask=bid + spread)


def posiciones(lotes=('0.02', '0.03')):
    # Lotes pendientes: el cierre histórico no se carga otra vez.
    return [
        CompraPasada(1, 'buy_previa', D('1.24950'), float(lotes[0])),
        VentaPasada(2, 'sell_previa', D('1.25050'), float(lotes[1])),
    ]


def configurar(clase, estrategia, n=1, previas=None, flat=False, spread=SPREAD):
    modelo = clase(spread=spread, estrategia=estrategia)
    modelo.set_precio_inicial(precio('1.25000', spread))
    aciertos = ['1.25100', '1.25200'][:n]
    fallos = ['1.24900', '1.25000'][:n]
    if flat:
        aciertos = fallos = ['1.25000'] * n
    modelo.set_precios(
        [precio(b, spread) for b in aciertos],
        [precio(b, spread) for b in fallos],
    )
    modelo.add_posiciones_pasadas(previas or [])
    return modelo


_OMITIDA = object()


def resolver_observando(modelo, bn=0.0, ta=_OMITIDA, tf=_OMITIDA):
    n = len(modelo._precios_acierto)
    ta = [999.0] * n if ta is _OMITIDA else ta
    tf = [-999.0] * n if tf is _OMITIDA else tf
    registro = {}
    construir = modelo._build_model
    aplicar = modelo._estrategia.aplicar
    with ExitStack() as stack:
        def observar_construccion(*args, **kwargs):
            ctx = construir(*args, **kwargs)
            registro['ctx'] = ctx
            solve_real = ctx.lp.Solve

            def observar_solve():
                registro['status'] = solve_real()
                return registro['status']

            stack.enter_context(patch.object(ctx.lp, 'Solve', side_effect=observar_solve))
            return ctx

        def observar_estrategia(**kwargs):
            registro['argumentos'] = kwargs
            registro['objetivo'] = aplicar(**kwargs)
            return registro['objetivo']

        stack.enter_context(patch.object(modelo, '_build_model', side_effect=observar_construccion))
        stack.enter_context(patch.object(modelo._estrategia, 'aplicar', side_effect=observar_estrategia))
        registro['par'] = modelo.solve(ta, tf, bn_acumulado=bn)
    return registro


def beneficio(lado, apertura, cotizacion):
    # Oráculo Decimal, sin usar Posicion.pl ni expresiones LP.
    return ((cotizacion.bid - apertura) if lado == 'compra'
            else (apertura - cotizacion.ask)) / POINT


def enumerar_n1(estrategia, previas, bn):
    """Enumera todos los lotes raíz y cierres previos; hojas determinadas.

    Devuelve el óptimo y TODOS los calendarios óptimos, en unidades .01.
    No importa ni construye un modelo OR-Tools.
    """
    p0, pa, pf = precio('1.25000'), precio('1.25100'), precio('1.24900')
    rangos = [range(int(round(p.lots_max / .01)) + 1) for p in previas]
    mejor, optimos = None, set()
    for x, y, *cierres in product(range(11), range(11), *rangos):
        buy, sell = x * STEP, y * STEP
        eq0 = D(str(bn)) - (buy + sell) * SPREAD / POINT
        eqa = D(str(bn)) + buy * beneficio('compra', p0.ask, pa) + sell * beneficio('venta', p0.bid, pa)
        eqf = D(str(bn)) + buy * beneficio('compra', p0.ask, pf) + sell * beneficio('venta', p0.bid, pf)
        for pos, t in zip(previas, cierres):
            lado = 'compra' if isinstance(pos, CompraPasada) else 'venta'
            lots, cierre = D(str(pos.lots_max)), t * STEP
            realizado0 = cierre * beneficio(lado, pos.open, p0)
            eq0 += lots * beneficio(lado, pos.open, p0)
            eqa += realizado0 + (lots - cierre) * beneficio(lado, pos.open, pa)
            eqf += realizado0 + (lots - cierre) * beneficio(lado, pos.open, pf)
        if estrategia is EstrategiaCustom and not (eqa >= eq0 and eqa >= 1 and eqa >= eqf):
            continue
        valor = eqf if estrategia is EstrategiaCustom else eqa
        calendario = (x, y, *cierres)
        if mejor is None or valor > mejor:
            mejor, optimos = valor, {calendario}
        elif valor == mejor:
            optimos.add(calendario)
    return float(mejor), optimos


class TestEquivalenciaModelos(unittest.TestCase):
    def comprobar_solucion(self, modelo, registro, bn):
        equities = comprobar_contabilidad(self, modelo, registro, bn)
        ctx = registro['ctx']
        # Comprueba las desigualdades efectivas, no las comentadas.
        for k in range(1, ctx.N):
            step = 1 if isinstance(modelo._estrategia, EstrategiaCustom) else 0
            self.assertGreaterEqual(equities[k + 1, 'a'] - equities[k, 'a'], step - TOL)
            self.assertGreaterEqual(equities[k + 1, 'f'] - equities[k, 'f'], -TOL)
        if isinstance(modelo._estrategia, EstrategiaCustom):
            self.assertGreaterEqual(equities[1, 'a'], equities[0] - TOL)
            for k in range(1, ctx.N + 1):
                self.assertGreaterEqual(equities[k, 'a'], 1 - TOL)
                self.assertGreaterEqual(equities[k, 'a'], equities[k, 'f'] - TOL)
            objetivo = sum(equities[k, 'f'] for k in range(1, ctx.N + 1))
        else:
            objetivo = sum(equities[k, 'a'] for k in range(1, ctx.N + 1))
        self.assertAlmostEqual(ctx.lp.Objective().Value(), objetivo, delta=TOL)

    def test_optimos_n1_con_oraculo_exhaustivo_y_alternativas(self):
        for estrategia in (EstrategiaMaximizarAcierto, EstrategiaCustom):
            for con_previas, bn in ((False, 0), (False, 3), (True, .30)):
                previas = posiciones() if con_previas else []
                optimo, calendarios = enumerar_n1(estrategia, previas, bn)
                if estrategia is EstrategiaCustom and con_previas:
                    self.assertEqual(len(calendarios), 3)
                valores = []
                for clase in MODELOS:
                    with self.subTest(modelo=clase.__name__, estrategia=estrategia.__name__, previas=con_previas, bn=bn):
                        modelo = configurar(clase, estrategia(), previas=posiciones() if con_previas else [])
                        r = resolver_observando(modelo, bn)
                        self.comprobar_solucion(modelo, r, bn)
                        ctx = r['ctx']
                        calendario = [round(ctx.C0.var.solution_value() / .01), round(ctx.V0.var.solution_value() / .01)]
                        for i, pos in enumerate(modelo._posiciones_pasadas):
                            cierres = ctx.cC if isinstance(pos, CompraPasada) else ctx.cV
                            calendario.append(round(cierres['past', i, 0].var.solution_value() / .01))
                        self.assertIn(tuple(calendario), calendarios)
                        self.assertAlmostEqual(ctx.lp.Objective().Value(), optimo, delta=TOL)
                        valores.append(ctx.lp.Objective().Value())
                self.assertAlmostEqual(valores[0], valores[1], delta=TOL)

    def test_horizonte_dos_y_eqc_con_aperturas_intermedias(self):
        for estrategia, valores in ((EstrategiaMaximizarAcierto, (33.68, 39.80)),
                                    (EstrategiaCustom, (-1.48, 1.36))):
            for con_previas in (False, True):
                bn = .30 if con_previas else 0
                resultados = []
                for clase in MODELOS:
                    with self.subTest(modelo=clase.__name__, estrategia=estrategia.__name__, previas=con_previas):
                        modelo = configurar(clase, estrategia(), n=2,
                                            previas=posiciones(('.01', '.01')) if con_previas else [])
                        r = resolver_observando(modelo, bn)
                        self.comprobar_solucion(modelo, r, bn)
                        ctx = r['ctx']
                        self.assertAlmostEqual(ctx.lp.Objective().Value(), valores[int(con_previas)], delta=TOL)
                        resultados.append(ctx.lp.Objective().Value())
                        if isinstance(ctx, FullModelContext):
                            self.assertEqual(set(ctx.EQC), {(1, 'a'), (2, 'a')})
                            for var in ctx.EQC.values():
                                self.assertEqual(ctx.lp.Objective().GetCoefficient(var), 0)
                                self.assertEqual((var.lb(), var.ub()), (-ctx.lp.infinity(), ctx.lp.infinity()))
                            if estrategia is EstrategiaMaximizarAcierto:
                                self.assertGreater(ctx.EQC[1, 'a'].solution_value(), ctx.EQ[1, 'a'].solution_value() + TOL)
                            self.assertAlmostEqual(ctx.EQC[2, 'a'].solution_value(), ctx.EQ[2, 'a'].solution_value(), delta=TOL)
                self.assertAlmostEqual(resultados[0], resultados[1], delta=TOL)

    def test_infactibilidad_con_status_real(self):
        for clase in MODELOS:
            with self.subTest(modelo=clase.__name__, caso='custom_plano'):
                modelo = configurar(clase, EstrategiaCustom(), flat=True)
                r = resolver_observando(modelo)
                self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
                self.assertIsNone(r['par'])
            with self.subTest(modelo=clase.__name__, caso='lote_fuera_rejilla'):
                previa = CompraPasada(7, 'fraccion', D('1.24950'), .015)
                modelo = configurar(clase, EstrategiaMaximizarAcierto(), previas=[previa])
                r = resolver_observando(modelo)
                self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
                self.assertIsNone(r['par'])

    def test_trayectorias_y_bandera_se_transmiten_sin_cambios(self):
        ta, tf = [123.0], [-456.0]
        for clase in MODELOS:
            for con_previas in (False, True):
                with self.subTest(modelo=clase.__name__, previas=con_previas):
                    modelo = configurar(clase, EstrategiaMaximizarAcierto(),
                                        previas=posiciones() if con_previas else [])
                    r = resolver_observando(modelo, bn=3, ta=ta, tf=tf)
                    self.comprobar_solucion(modelo, r, 3)
                    self.assertIs(r['argumentos']['trayectoria_acierto'], ta)
                    self.assertIs(r['argumentos']['trayectoria_fallo'], tf)
                    self.assertEqual(r['argumentos']['has_posiciones_pasadas'], con_previas)
                    problema = r['par'][0]
                    self.assertEqual(problema.trayectoria_acierto, tuple(ta))
                    self.assertEqual(problema.trayectoria_fallo, tuple(tf))
        self.assertEqual((ta, tf), ([123.0], [-456.0]))

    def test_observador_distingue_none_explicito_de_argumento_omitido(self):
        for clase in MODELOS:
            modelo = configurar(clase, EstrategiaMaximizarAcierto())
            explicito = resolver_observando(modelo, ta=None, tf=None)
            self.assertIsNone(explicito['argumentos']['trayectoria_acierto'])
            self.assertIsNone(explicito['argumentos']['trayectoria_fallo'])
            self.assertIsNone(explicito['par'][0].trayectoria_acierto)
            omitido = resolver_observando(modelo)
            self.assertEqual(omitido['argumentos']['trayectoria_acierto'], [999.])
            self.assertEqual(omitido['argumentos']['trayectoria_fallo'], [-999.])

    def test_repeticion_con_contextos_independientes(self):
        for clase in MODELOS:
            with self.subTest(modelo=clase.__name__):
                modelo = configurar(clase, EstrategiaMaximizarAcierto(), n=2, previas=posiciones())
                entradas = tuple(modelo._posiciones_pasadas)
                r1 = resolver_observando(modelo, bn=.30)
                r2 = resolver_observando(modelo, bn=.30)
                for r in (r1, r2):
                    self.comprobar_solucion(modelo, r, .30)
                self.assertIsNot(r1['ctx'].lp, r2['ctx'].lp)
                self.assertEqual(r1['ctx'].lp.NumVariables(), r2['ctx'].lp.NumVariables())
                self.assertEqual(r1['ctx'].lp.NumConstraints(), r2['ctx'].lp.NumConstraints())
                self.assertAlmostEqual(r1['ctx'].lp.Objective().Value(), r2['ctx'].lp.Objective().Value(), delta=TOL)
                self.assertEqual(tuple(modelo._posiciones_pasadas), entradas)
                self.assertEqual([p.lots_max for p in entradas], [.02, .03])

    def test_optimos_alternativos_sin_spread(self):
        # Todas las 121 parejas de aperturas raíz tienen valor cero.
        for clase in MODELOS:
            with self.subTest(modelo=clase.__name__):
                modelo = configurar(clase, EstrategiaMaximizarAcierto(), flat=True, spread=D(0))
                r = resolver_observando(modelo)
                self.comprobar_solucion(modelo, r, 0)
                self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), 0, delta=TOL)

    def test_eqc_es_variable_ligada_antes_de_resolver(self):
        modelo = configurar(FullDifferencesSolver, EstrategiaMaximizarAcierto())
        ctx = modelo._build_model(0, False)
        # Usarla en una restricción de este test prueba que EQC existe dentro
        # del LP. No se añade esa protección al solver ni a sus estrategias.
        ctx.lp.Add(ctx.EQC[1, 'a'] <= 0)
        objetivo = modelo._estrategia.aplicar(ctx.lp, ctx.EQ, ctx.N, [0], [0], False)
        self.assertEqual(ctx.lp.Solve(), pywraplp.Solver.OPTIMAL)
        self.assertAlmostEqual(objetivo.solution_value(), 0, delta=TOL)
        self.assertAlmostEqual(ctx.EQC[1, 'a'].solution_value(), ctx.EQ[1, 'a'].solution_value(), delta=TOL)

    def test_maximin_conserva_el_error_conocido_sin_parchear_estrategia(self):
        # Caracterización del bloqueo, no validación matemática de Maximin.
        for clase in MODELOS:
            for con_previas in (False, True):
                with self.subTest(modelo=clase.__name__, previas=con_previas):
                    modelo = configurar(clase, EstrategiaMaximinFallo(),
                                        previas=posiciones() if con_previas else [])
                    with self.assertRaisesRegex(NameError, 'trayectoria'):
                        modelo.solve([0], [0], bn_acumulado=.30)


if __name__ == '__main__':
    unittest.main(verbosity=2)
