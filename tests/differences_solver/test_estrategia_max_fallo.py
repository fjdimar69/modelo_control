"""Validación determinista de R01/R02/O01 de EstrategiaMaxFallo."""

from decimal import Decimal as D
from inspect import signature
from itertools import product
import unittest

from ortools.linear_solver import pywraplp

from auditoria_soluciones import comprobar_contabilidad
from test_equivalencia_modelos import (
    MODELOS, TOL, LOT_TOL, configurar, posiciones, precio, resolver_observando,
)
from lp_model import EstrategiaMaxFallo
from lp_model.differences_solver_estrategias import EstrategiaMaxFallo as ClaseModulo
from lp_model.posiciones import CompraPasada
from lp_model.differences_solver_estrategias import SolverEstrategia


def oraculo_n1(previas, bn, piso):
    """Enumera lotes y cierres previos con Decimal, sin usar el modelo LP.

    Fixture: bid raíz 1.25000, acierto 1.25100, fallo 1.24900, spread .00012.
    Cada lote comprado gana 88 en acierto y pierde 112 en fallo; la venta
    pierde 112 y gana 88 respectivamente. Las hojas liquidan el remanente.
    """
    mejor, optimos = None, set()
    rangos = [range(int(round(p.lots_max * 100)) + 1) for p in previas]
    for buy, sell, *cierres in product(range(11), range(11), *rangos):
        c, v = D(buy) / 100, D(sell) / 100
        a = D(str(bn)) + 88 * c - 112 * v
        f = D(str(bn)) - 112 * c + 88 * v
        for pos, cierre in zip(previas, cierres):
            lots, cerrado = D(str(pos.lots_max)), D(cierre) / 100
            compra = isinstance(pos, CompraPasada)
            def pnl(bid):
                cambio = bid - pos.open if compra else pos.open - (bid + D('.00012'))
                return cambio / D('.00001')
            realizado = cerrado * pnl(D('1.25000'))
            a += realizado + (lots - cerrado) * pnl(D('1.25100'))
            f += realizado + (lots - cerrado) * pnl(D('1.24900'))
        if a < D(str(piso)):
            continue
        if mejor is None or f > mejor:
            mejor, optimos = f, {(buy, sell, *cierres)}
        elif f == mejor:
            optimos.add((buy, sell, *cierres))
    return mejor, optimos


class TestEstrategiaMaxFallo(unittest.TestCase):
    def comprobar(self, modelo, registro, bn, ta):
        # Auditoría de eventos/precios independiente de la estrategia y del DTO.
        eq = comprobar_contabilidad(self, modelo, registro, bn)
        n = registro['ctx'].N
        for k, piso in enumerate(ta, 1):
            self.assertGreaterEqual(eq[k, 'a'], float(piso) - TOL)  # R01
        for k in range(2, n + 1):
            self.assertGreaterEqual(eq[k, 'a'], eq[k, 'f'] - TOL)  # R02
        objetivo = sum((n - k + 1) * eq[k, 'f'] for k in range(1, n + 1))
        self.assertAlmostEqual(registro['ctx'].lp.Objective().Value(), objetivo, delta=TOL)  # O01
        self.assertEqual(registro['par'][0].uso_trayectorias, {'a': 'suelo', 'f': 'ignorada'})
        return eq

    def fijo(self, aciertos, fallos, pisos, previas=False, eq0=100):
        lp = pywraplp.Solver.CreateSolver('SCIP')
        eq = {0: lp.NumVar(eq0, eq0, 'EQ0')}
        for k, (a, f) in enumerate(zip(aciertos, fallos), 1):
            eq[k, 'a'] = lp.NumVar(a, a, f'EQ{k}a')
            eq[k, 'f'] = lp.NumVar(f, f, f'EQ{k}f')
        objetivo = EstrategiaMaxFallo().aplicar(lp, eq, len(aciertos), pisos, None, previas)
        return lp, eq, objetivo

    def test_api_importacion_firma_y_metadatos(self):
        self.assertIs(EstrategiaMaxFallo, ClaseModulo)
        estrategia = EstrategiaMaxFallo()
        self.assertIsInstance(estrategia, SolverEstrategia)
        self.assertEqual(signature(EstrategiaMaxFallo.aplicar), signature(SolverEstrategia.aplicar))
        self.assertEqual(estrategia.escenario_trayectoria, 'a')
        self.assertEqual(estrategia.uso_trayectorias, {'a': 'suelo', 'f': 'ignorada'})

    def test_r01_r02_o01_coeficientes_indices_y_ausencia_de_extras(self):
        # Equities negativos y decrecientes, raíz por encima del acierto;
        # F1>A1 es válido: no se exige comparación en k=1 ni monotonía.
        formulaciones = []
        for previas in (False, True):
            lp, eq, obj = self.fijo([-3, -4, -6], [5, -5, -7], [-3, -4, -6], previas)
            self.assertEqual(lp.NumVariables(), 8)
            self.assertEqual(lp.NumConstraints(), 6)  # R01:3 + R02:2 + O01:1
            filas = lp.constraints()
            for k, piso in enumerate((-3, -4, -6), 1):
                fila = filas[k - 1]
                self.assertEqual((fila.lb(), fila.ub()), (piso, lp.infinity()))
                for key, var in eq.items():
                    self.assertEqual(fila.GetCoefficient(var), int(key == (k, 'a')))
            for k in (2, 3):
                fila = filas[k + 1]
                self.assertEqual((fila.lb(), fila.ub()), (0, lp.infinity()))
                for key, var in eq.items():
                    esperado = 1 if key == (k, 'a') else -1 if key == (k, 'f') else 0
                    self.assertEqual(fila.GetCoefficient(var), esperado)
            # La definición del objetivo liga obj con pesos 3,2,1 en fallo.
            definicion = filas[-1]
            self.assertEqual((definicion.lb(), definicion.ub()), (0, 0))
            self.assertEqual(definicion.GetCoefficient(obj), 1)
            for key, var in eq.items():
                esperado = -(4 - key[0]) if isinstance(key, tuple) and key[1] == 'f' else 0
                self.assertEqual(definicion.GetCoefficient(var), esperado)
            self.assertTrue(lp.Objective().maximization())
            self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
            self.assertAlmostEqual(obj.solution_value(), -2, delta=TOL)
            formulaciones.append(lp.ExportModelAsLpFormat(False))
        self.assertEqual(*formulaciones)

    def test_r01_rechaza_violacion_en_cada_instante(self):
        for k in range(3):
            with self.subTest(k=k + 1):
                pisos = [-3, -4, -6]
                pisos[k] += 1
                lp, _, _ = self.fijo([-3, -4, -6], [5, -5, -7], pisos)
                self.assertEqual(lp.Solve(), pywraplp.Solver.INFEASIBLE)

    def test_r02_rechaza_violacion_desde_dos_y_admite_igualdad(self):
        for k in (2, 3):
            with self.subTest(k=k):
                fallos = [5, -5, -7]
                fallos[k - 1] = [-3, -4, -6][k - 1] + 1
                lp, _, _ = self.fijo([-3, -4, -6], fallos, [-3, -4, -6])
                self.assertEqual(lp.Solve(), pywraplp.Solver.INFEASIBLE)
        lp, _, _ = self.fijo([-3, -4, -6], [5, -4, -6], [-3, -4, -6])
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)

    def test_n1_excluye_raiz_y_comparacion_entre_escenarios(self):
        lp, _, obj = self.fijo([-2], [4], [-2], eq0=100)
        self.assertEqual(lp.NumConstraints(), 2)
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
        self.assertAlmostEqual(obj.solution_value(), 4, delta=TOL)

    def test_o01_prefiere_fallo_cercano_frente_a_suma_simple(self):
        lp = pywraplp.Solver.CreateSolver('SCIP')
        eleccion = lp.BoolVar('eleccion')
        eq = {0: lp.NumVar(0, 0, 'EQ0')}
        for k in (1, 2):
            eq[k, 'a'] = lp.NumVar(10, 10, f'A{k}')
            eq[k, 'f'] = lp.NumVar(0, 3, f'F{k}')
        lp.Add(eq[1, 'f'] == 2 * eleccion)
        lp.Add(eq[2, 'f'] == 3 * (1 - eleccion))
        obj = EstrategiaMaxFallo().aplicar(lp, eq, 2, [0, 0], None, False)
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
        # (F1,F2)=(2,0): ponderada=4; (0,3): ponderada=3, suma simple=3.
        self.assertAlmostEqual(eleccion.solution_value(), 1, delta=TOL)
        self.assertAlmostEqual(obj.solution_value(), 4, delta=TOL)

    def test_n1_oraculo_decimal_con_y_sin_operaciones_anteriores(self):
        for previas, bn, piso in product((False, True), (0, .30, 3), (0, .88, 4.4)):
            anteriores = posiciones() if previas else []
            esperado, optimos = oraculo_n1(anteriores, bn, piso)
            self.assertIsNotNone(esperado)
            valores = []
            for clase in MODELOS:
                with self.subTest(modelo=clase.__name__, previas=previas, bn=bn, piso=piso):
                    modelo = configurar(clase, EstrategiaMaxFallo(), previas=anteriores)
                    r = resolver_observando(modelo, bn, ta=[piso], tf=None)
                    self.comprobar(modelo, r, bn, [piso])
                    ctx = r['ctx']
                    calendario = [round(ctx.C0.var.solution_value() * 100),
                                  round(ctx.V0.var.solution_value() * 100)]
                    for j, pos in enumerate(anteriores):
                        cierres = ctx.cC if isinstance(pos, CompraPasada) else ctx.cV
                        calendario.append(round(cierres['past', j, 0].var.solution_value() * 100))
                    self.assertIn(tuple(calendario), optimos)
                    valor = ctx.lp.Objective().Value()
                    self.assertAlmostEqual(valor, float(esperado), delta=TOL)
                    valores.append(valor)
            self.assertAlmostEqual(*valores, delta=TOL)
        # Referencia calculable a mano: comprar .01 para alcanzar .88
        # pierde 1.12 en fallo. Con piso cero, no operar permite objetivo 0.
        self.assertEqual(oraculo_n1([], 0, .88)[0], D('-1.12'))
        self.assertEqual(oraculo_n1([], 0, 0)[0], D(0))

    def test_n2_n3_integracion_y_equivalencia_de_objetivos(self):
        for n, previas in product((2, 3), (False, True)):
            valores = []
            for clase in MODELOS:
                with self.subTest(modelo=clase.__name__, n=n, previas=previas):
                    modelo = configurar(clase, EstrategiaMaxFallo(), previas=posiciones() if previas else [])
                    modelo.set_precios([precio(b) for b in ('1.25100', '1.25200', '1.25300')[:n]],
                                       [precio(b) for b in ('1.24900', '1.25000', '1.25100')[:n]])
                    pisos = [.88] * n
                    r = resolver_observando(modelo, .30, ta=pisos, tf=None)
                    self.comprobar(modelo, r, .30, pisos)
                    valores.append(r['ctx'].lp.Objective().Value())
            # Se permiten calendarios alternativos; se compara el objetivo.
            self.assertAlmostEqual(*valores, delta=TOL)

    def test_n2_n3_precios_planos_oraculo_constante_y_suelos_activos(self):
        for n, previas in product((2, 3), (False, True)):
            # Sin spread ni movimiento: nuevas operaciones tienen PL cero.
            # BUY .02 a 1.24950 -> 1; SELL .03 a 1.25050 -> 1.5; BN=.30.
            equity = 2.8 if previas else .3
            esperado = equity * n * (n + 1) / 2
            for clase in MODELOS:
                with self.subTest(modelo=clase.__name__, n=n, previas=previas):
                    modelo = configurar(clase, EstrategiaMaxFallo(), previas=posiciones() if previas else [],
                                         spread=D(0))
                    modelo.set_precios([precio('1.25000', D(0))] * n,
                                       [precio('1.25000', D(0))] * n)
                    r = resolver_observando(modelo, .30, ta=[equity] * n, tf=None)
                    eq = self.comprobar(modelo, r, .30, [equity] * n)
                    for k in range(1, n + 1):
                        for s in ('a', 'f'):
                            self.assertAlmostEqual(eq[k, s], equity, delta=TOL)
                    self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), esperado, delta=TOL)

    def test_suelo_imposible_en_cada_instante_estado_real(self):
        for clase, previas, k in product(MODELOS, (False, True), (0, 1, 2)):
            with self.subTest(modelo=clase.__name__, previas=previas, k=k + 1):
                modelo = configurar(clase, EstrategiaMaxFallo(), previas=posiciones() if previas else [])
                modelo.set_precios([precio(b) for b in ('1.25100', '1.25200', '1.25300')],
                                   [precio(b) for b in ('1.24900', '1.25000', '1.25100')])
                pisos = [-999] * 3
                pisos[k] = 10000
                r = resolver_observando(modelo, .30, ta=pisos, tf=None)
                self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
                self.assertIsNone(r['par'])

    def test_tf_ignorada_sin_mutacion_y_contextos_independientes(self):
        estrategia = EstrategiaMaxFallo()  # Reutilizada en modelos distintos.
        for clase, previas in product(MODELOS, (False, True)):
            formulaciones, objetivos = [], []
            modelo = configurar(clase, estrategia, n=2, previas=posiciones() if previas else [])
            anteriores = [(p.ticket, p.open, p.lots_max) for p in modelo._posiciones_pasadas]
            contextos = []
            for tf in (None, [], [0, 0], [1e30, -1e30], [float('nan'), 'ignorado']):
                with self.subTest(modelo=clase.__name__, previas=previas, tf=tf):
                    ta = [.88, .88]
                    copia_a = ta[:]
                    copia_f = tf[:] if tf is not None else None
                    r = resolver_observando(modelo, .30, ta=ta, tf=tf)
                    self.comprobar(modelo, r, .30, ta)
                    self.assertEqual(ta, copia_a)
                    self.assertEqual(tf, copia_f)
                    self.assertIs(r['argumentos']['trayectoria_acierto'], ta)
                    self.assertIs(r['argumentos']['trayectoria_fallo'], tf)
                    ctx = r['ctx']
                    contextos.append(ctx.lp)
                    formulaciones.append(ctx.lp.ExportModelAsLpFormat(False))
                    objetivos.append(ctx.lp.Objective().Value())
            self.assertEqual(len({id(lp) for lp in contextos}), len(contextos))
            self.assertTrue(all(f == formulaciones[0] for f in formulaciones))
            for valor in objetivos:
                self.assertAlmostEqual(valor, objetivos[0], delta=TOL)
            self.assertEqual(anteriores, [(p.ticket, p.open, p.lots_max)
                                          for p in modelo._posiciones_pasadas])

    def test_ta_invalida_se_rechaza_antes_de_mutar_modelo(self):
        invalidas = (None, [], [0, 1], '0', b'0', {0: 0}, iter([0]), [True], ['0'], [None],
                     [float('nan')], [float('inf')], [-float('inf')], [1j], [10 ** 400], [D('0')])
        for clase in MODELOS:
            for ta in invalidas:
                with self.subTest(modelo=clase.__name__, ta=ta):
                    modelo = configurar(clase, EstrategiaMaxFallo())
                    ctx = modelo._build_model(0, False)
                    antes = (ctx.lp.NumVariables(), ctx.lp.NumConstraints())
                    with self.assertRaises(ValueError):
                        modelo._estrategia.aplicar(ctx.lp, ctx.EQ, ctx.N, ta, None, False)
                    self.assertEqual(antes, (ctx.lp.NumVariables(), ctx.lp.NumConstraints()))
                    with self.assertRaises(ValueError):
                        modelo.solve(ta, None)
            modelo = configurar(clase, EstrategiaMaxFallo(), n=2)
            ctx = modelo._build_model(0, False)
            antes = (ctx.lp.NumVariables(), ctx.lp.NumConstraints())
            with self.assertRaises(ValueError):
                modelo._estrategia.aplicar(ctx.lp, ctx.EQ, 2, [0, float('nan')], None, False)
            self.assertEqual(antes, (ctx.lp.NumVariables(), ctx.lp.NumConstraints()))

    def test_horizonte_invalido_y_tupla_valida(self):
        for n in (0, -1, True, 1.5, '1', None):
            with self.subTest(n=n):
                lp = pywraplp.Solver.CreateSolver('SCIP')
                with self.assertRaises(ValueError):
                    EstrategiaMaxFallo().aplicar(lp, {}, n, None, None, False)
                self.assertEqual((lp.NumVariables(), lp.NumConstraints()), (0, 0))
        for clase in MODELOS:
            modelo = configurar(clase, EstrategiaMaxFallo())
            r = resolver_observando(modelo, ta=(.88,), tf=None)
            self.comprobar(modelo, r, 0, (.88,))


if __name__ == '__main__':
    unittest.main(verbosity=2)
