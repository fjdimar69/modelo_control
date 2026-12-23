"""Aceptación de SPEC-006B con backend real y oráculos independientes."""

from decimal import Decimal as D
from itertools import product
import unittest

from ortools.linear_solver import pywraplp

from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from lp_model.differences_solver_estrategias import SolverEstrategia
from lp_model.full_differences_solver import FullModelContext
from lp_model.posiciones import CompraPasada
from auditoria_soluciones import comprobar_contabilidad
from test_equivalencia_modelos import (
    MODELOS, TOL, configurar, posiciones, precio,
    resolver_observando,
)


def valores_objetivo(eqa):
    """Oráculo aritmético; el orden coincide con FINAL, SUMA, PONDERADA."""
    return (eqa[-1], sum(eqa),
            sum((len(eqa) - i) * v for i, v in enumerate(eqa)))


def puntos(lado, apertura, cotizacion):
    diferencia = (cotizacion.bid - apertura if lado == 'compra'
                  else apertura - cotizacion.ask)
    return diferencia / D('0.00001')


def oraculo_n1(previas, bn, piso):
    """Enumeración Decimal de lotes raíz y cierres previos en k=0."""
    p0, pa, pf = precio('1.25000'), precio('1.25100'), precio('1.24900')
    rangos = [range(int(D(str(p.lots_max)) * 100) + 1) for p in previas]
    mejor, optimos = None, set()
    for x, y, *cierres in product(range(11), range(11), *rangos):
        eqa, eqf = D(str(bn)), D(str(bn))
        for lado, apertura, q in (('compra', p0.ask, x), ('venta', p0.bid, y)):
            eqa += D(q) / 100 * puntos(lado, apertura, pa)
            eqf += D(q) / 100 * puntos(lado, apertura, pf)
        for pos, cierre in zip(previas, cierres):
            lado = 'compra' if isinstance(pos, CompraPasada) else 'venta'
            q, c = D(str(pos.lots_max)), D(cierre) / 100
            realizado = c * puntos(lado, pos.open, p0)
            eqa += realizado + (q - c) * puntos(lado, pos.open, pa)
            eqf += realizado + (q - c) * puntos(lado, pos.open, pf)
        if eqf < D(str(piso)):
            continue
        calendario = (x, y, *cierres)
        if mejor is None or eqa > mejor:
            mejor, optimos = eqa, {calendario}
        elif eqa == mejor:
            optimos.add(calendario)
    return mejor, optimos


def oraculo_n2(previas, bn, pisos, segundo_acierto='1.25200'):
    """Enumera calendarios N=2 sin construir LP ni usar Posicion.pl.

    Los precios del fixture son puntos enteros. Un lote .01 por un punto
    equivale a .01 unidades de EQ: trabajamos con enteros en centésimas.
    Las hojas cierran el remanente; solo enumeramos cierres raíz/1a.
    Guardamos todos los vectores EQ óptimos, admitiendo planes alternativos.
    """
    p0 = precio('1.25000')
    nodos = [precio(b) for b in ('1.25100', '1.24900', segundo_acierto, '1.25000')]

    def ganancias(lado, apertura):
        gs = [puntos(lado, apertura, p) for p in [p0] + nodos]
        assert all(g == int(g) for g in gs)
        return [int(g) for g in gs]

    fuentes = []
    for lado, apertura in (('compra', p0.ask), ('venta', p0.bid)):
        _, ga, gf, gaa, gaf = ganancias(lado, apertura)
        fuentes.append([
            (q * ga, q * gf, c * ga + (q - c) * gaa, c * ga + (q - c) * gaf)
            for q in range(11) for c in range(q + 1)
        ])
    for pos in previas:
        lado = 'compra' if isinstance(pos, CompraPasada) else 'venta'
        g0, ga, gf, gaa, gaf = ganancias(lado, pos.open)
        q = int(D(str(pos.lots_max)) * 100)
        fuentes.append([
            (c0 * g0 + (q - c0) * ga, c0 * g0 + (q - c0) * gf,
             c0 * g0 + c1 * ga + (q - c0 - c1) * gaa,
             c0 * g0 + c1 * ga + (q - c0 - c1) * gaf)
            for c0 in range(q + 1) for c1 in range(q - c0 + 1)
        ])

    # Aperturas propias de 1a: coste de spread inmediato y cierre en 2a/2f.
    pa = nodos[0]
    _, gc, _, gca, gcf = ganancias('compra', pa.ask)
    _, gv, _, gva, gvf = ganancias('venta', pa.bid)
    nuevas = [(u * gc + v * gv, u * gca + v * gva, u * gcf + v * gvf)
              for u in range(11) for v in range(11)]
    base = int(D(str(bn)) * 100)
    limites = [D(str(p)) * 100 for p in pisos]
    mejores, optimos = [None] * 3, [set(), set(), set()]
    for contribuciones in product(*fuentes):
        a1, f1, a2, f2 = [base + sum(c[i] for c in contribuciones) for i in range(4)]
        if f1 < limites[0]:
            continue
        for da1, da2, df2 in nuevas:
            if f2 + df2 < limites[1]:
                continue
            vector = (a1 + da1, f1, a2 + da2, f2 + df2)
            for i, valor in enumerate(valores_objetivo((vector[0], vector[2]))):
                if mejores[i] is None or valor > mejores[i]:
                    mejores[i], optimos[i] = valor, {vector}
                elif valor == mejores[i]:
                    optimos[i].add(vector)
    return mejores, optimos


class TestEstrategiaEquity(unittest.TestCase):
    def comprobar(self, modelo, registro, bn, modo, pisos):
        equities = comprobar_contabilidad(self, modelo, registro, bn)
        ctx = registro['ctx']
        for k, piso in enumerate(pisos, 1):
            self.assertGreaterEqual(equities[k, 'f'], piso - TOL)
        i = list(ObjetivoEquity).index(modo)
        esperado = valores_objetivo([equities[k, 'a'] for k in range(1, ctx.N + 1)])[i]
        self.assertAlmostEqual(ctx.lp.Objective().Value(), esperado, delta=TOL)
        problema = registro['par'][0]
        self.assertEqual([p.ticket for p in problema.posiciones_pasadas],
                         [p.ticket for p in modelo._posiciones_pasadas])
        if isinstance(ctx, FullModelContext):
            for var in ctx.EQC.values():
                self.assertEqual(ctx.lp.Objective().GetCoefficient(var), 0)
            self.assertAlmostEqual(ctx.EQC[ctx.N, 'a'].solution_value(),
                                   equities[ctx.N, 'a'], delta=TOL)
        return equities

    def test_api_y_seleccion_explicita(self):
        self.assertEqual(len(ObjetivoEquity), 3)
        for modo in ObjetivoEquity:
            estrategia = EstrategiaMaximizarEquityConTrayectoriaFallo(modo)
            self.assertIsInstance(estrategia, SolverEstrategia)
            self.assertEqual(estrategia.escenario_trayectoria, 'f')
        with self.assertRaises(TypeError):
            EstrategiaMaximizarEquityConTrayectoriaFallo()
        for invalido in (None, 'FINAL', 1, True):
            with self.subTest(objetivo=invalido), self.assertRaises(ValueError):
                EstrategiaMaximizarEquityConTrayectoriaFallo(invalido)

    def test_n1_oraculo_tres_objetivos_y_estado_previo(self):
        for previas, bn in ((False, 0), (False, 3), (True, .30)):
            for piso in (-999, -5.6, 0):
                esperado, optimos = oraculo_n1(posiciones() if previas else [], bn, piso)
                self.assertIsNotNone(esperado)
                for modo in ObjetivoEquity:
                    valores = []
                    for clase in MODELOS:
                        with self.subTest(modelo=clase.__name__, modo=modo, previas=previas, bn=bn, piso=piso):
                            modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo),
                                                previas=posiciones() if previas else [])
                            r = resolver_observando(modelo, bn, tf=[piso])
                            valores.append(r['ctx'].lp.Objective().Value())
                            self.comprobar(modelo, r, bn, modo, [piso])
                            ctx = r['ctx']
                            calendario = [round(ctx.C0.var.solution_value() * 100),
                                          round(ctx.V0.var.solution_value() * 100)]
                            for j, p in enumerate(modelo._posiciones_pasadas):
                                cierres = ctx.cC if isinstance(p, CompraPasada) else ctx.cV
                                calendario.append(round(cierres['past', j, 0].var.solution_value() * 100))
                            self.assertIn(tuple(calendario), optimos)
                            self.assertAlmostEqual(valores[-1], float(esperado), delta=TOL)
                            if not previas and bn == 0 and piso == -5.6:
                                self.assertAlmostEqual(ctx.EQ[1, 'f'].solution_value(), piso, delta=TOL)
                    with self.subTest(equivalencia=True, modo=modo, previas=previas, bn=bn, piso=piso):
                        self.assertAlmostEqual(*valores, delta=TOL)

    def test_n2_oraculo_pisos_y_equivalencia(self):
        for previas in (False, True):
            bn, pisos = (.30 if previas else 0), [-5.6, -2.24]
            anteriores = posiciones(('.01', '.01')) if previas else []
            esperados, optimos = oraculo_n2(anteriores, bn, pisos)
            for i, modo in enumerate(ObjetivoEquity):
                valores = []
                for clase in MODELOS:
                    with self.subTest(modelo=clase.__name__, modo=modo, previas=previas):
                        modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo), n=2,
                                            previas=posiciones(('.01', '.01')) if previas else [])
                        r = resolver_observando(modelo, bn, tf=pisos)
                        valores.append(r['ctx'].lp.Objective().Value())
                        eq = self.comprobar(modelo, r, bn, modo, pisos)
                        vector = tuple(round(eq[k, s] * 100) for k, s in ((1, 'a'), (1, 'f'), (2, 'a'), (2, 'f')))
                        self.assertIn(vector, optimos[i])
                        self.assertAlmostEqual(valores[-1], esperados[i] / 100, delta=TOL)
                with self.subTest(equivalencia=True, modo=modo, previas=previas):
                    self.assertAlmostEqual(*valores, delta=TOL)

    def test_casos_que_distinguen_los_objetivos(self):
        for segundo, coinciden in (('1.25118', (1, 2)), ('1.25130', (0, 1))):
            esperados, optimos = oraculo_n2([], 0, [-999, -999], segundo)
            # Comparamos conjuntos de equities, no valores de objetivos que
            # tienen distinta escala. Estos fixtures separan las preferencias.
            x, y = coinciden
            self.assertTrue(optimos[x] & optimos[y])
            otro = ({0, 1, 2} - {x, y}).pop()
            self.assertFalse(optimos[otro] & (optimos[x] | optimos[y]))
            for i, modo in enumerate(ObjetivoEquity):
                valores = []
                for clase in MODELOS:
                    with self.subTest(modelo=clase.__name__, modo=modo, segundo=segundo):
                        modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo), n=2)
                        modelo.set_precios([precio('1.25100'), precio(segundo)],
                                          [precio('1.24900'), precio('1.25000')])
                        r = resolver_observando(modelo, tf=[-999, -999])
                        eq = self.comprobar(modelo, r, 0, modo, [-999, -999])
                        vector = tuple(round(eq[k, s] * 100) for k, s in ((1, 'a'), (1, 'f'), (2, 'a'), (2, 'f')))
                        self.assertIn(vector, optimos[i])
                        valores.append(r['ctx'].lp.Objective().Value())
                        self.assertAlmostEqual(valores[-1], esperados[i] / 100, delta=TOL)
                with self.subTest(equivalencia=True, modo=modo, segundo=segundo):
                    self.assertAlmostEqual(*valores, delta=TOL)

    def test_independencia_acierto_y_listas_intactas(self):
        for clase, modo, previas in product(MODELOS, ObjetivoEquity, (False, True)):
            formulaciones, valores = [], []
            for ta in ([], [1e30, -1e30], [float('nan'), 'ignorado']):
                with self.subTest(modelo=clase.__name__, modo=modo, previas=previas, ta=ta):
                    modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo), n=2,
                                        previas=posiciones() if previas else [])
                    tf = [-5.6, -2.24]
                    copia_a, copia_f = ta[:], tf[:]
                    r = resolver_observando(modelo, .30, ta=ta, tf=tf)
                    self.comprobar(modelo, r, .30, modo, tf)
                    self.assertEqual(ta, copia_a)
                    self.assertEqual(tf, copia_f)
                    self.assertIs(r['argumentos']['trayectoria_acierto'], ta)
                    self.assertIs(r['argumentos']['trayectoria_fallo'], tf)
                    formulaciones.append(r['ctx'].lp.ExportModelAsLpFormat(False))
                    valores.append(r['ctx'].lp.Objective().Value())
            self.assertEqual(formulaciones[0], formulaciones[1])
            self.assertEqual(formulaciones[0], formulaciones[2])
            self.assertAlmostEqual(valores[0], valores[1], delta=TOL)
            self.assertAlmostEqual(valores[0], valores[2], delta=TOL)

    def test_restricciones_exactas_y_equity_decreciente(self):
        # LP pequeño con EQ fijados: permite aislar lo que añade la estrategia.
        # EQ0 es negativo; acierto/fallo decrecen y EQa no siempre supera EQf.
        # Cada piso es distinto y activo, incluidos k=1, k=2 y k=N.
        formulaciones = []
        for modo, previas in product(ObjetivoEquity, (False, True)):
            lp = pywraplp.Solver.CreateSolver('SCIP')
            EQ = {0: lp.NumVar(-100, -100, 'EQ0')}
            for k, (a, f) in enumerate(((1, 3), (-2, 1), (-4, -5)), 1):
                EQ[k, 'a'] = lp.NumVar(a, a, f'EQ{k}a')
                EQ[k, 'f'] = lp.NumVar(f, f, f'EQ{k}f')
            estrategia = EstrategiaMaximizarEquityConTrayectoriaFallo(modo)
            obj = estrategia.aplicar(lp, EQ, 3, None, [3, 1, -5], previas)
            self.assertEqual(lp.NumVariables(), 8)
            self.assertEqual(lp.NumConstraints(), 4)  # 3 pisos + definición del objetivo.
            restricciones = lp.constraints()
            for k, piso in enumerate((3, 1, -5), 1):
                c = restricciones[k - 1]
                self.assertEqual((c.lb(), c.ub()), (piso, lp.infinity()))
                for key, var in EQ.items():
                    self.assertEqual(c.GetCoefficient(var), int(key == (k, 'f')))
            self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
            esperado = valores_objetivo((1, -2, -4))[list(ObjetivoEquity).index(modo)]
            self.assertAlmostEqual(obj.solution_value(), esperado, delta=TOL)
            formulaciones.append(lp.ExportModelAsLpFormat(False))
        for i in range(0, 6, 2):
            self.assertEqual(formulaciones[i], formulaciones[i + 1])

    def test_piso_en_cada_instante_e_infactibilidad_real(self):
        for clase, modo, previas, nodo in product(MODELOS, ObjetivoEquity, (False, True), (0, 1, 2)):
            with self.subTest(modelo=clase.__name__, modo=modo, previas=previas, nodo=nodo):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo), n=2,
                                    previas=posiciones() if previas else [])
                modelo.set_precios([precio(b) for b in ('1.25100', '1.25200', '1.25300')],
                                  [precio(b) for b in ('1.24900', '1.25000', '1.25100')])
                pisos = [-999, -999, -999]
                pisos[nodo] = 10000  # Superior a cualquier beneficio de estos lotes/precios.
                r = resolver_observando(modelo, .30, tf=pisos)
                self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
                self.assertIsNone(r['par'])

    def test_n3_piso_intermedio_activo_y_extremos_holgados(self):
        # Con precios planos sin spread ninguna apertura nueva gana o pierde.
        # El valor de las previas es constante: .01*50 + .01*50 = 1.
        for clase, modo, previas in product(MODELOS, ObjetivoEquity, (False, True)):
            with self.subTest(modelo=clase.__name__, modo=modo, previas=previas):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo),
                                    previas=posiciones(('.01', '.01')) if previas else [], spread=D(0))
                modelo.set_precios([precio('1.25000', D(0)) for _ in range(3)],
                                  [precio('1.25000', D(0)) for _ in range(3)])
                equity = 1.3 if previas else .3
                pisos = [-10, equity, -20]
                r = resolver_observando(modelo, .30, tf=pisos)
                eq = self.comprobar(modelo, r, .30, modo, pisos)
                for k in range(1, 4):
                    for s in ('a', 'f'):
                        self.assertAlmostEqual(eq[k, s], equity, delta=TOL)

    def test_trayectorias_invalidas_antes_de_mutar_lp(self):
        invalidas = (None, [], [0, 1], '0', b'0', {0: 0}, iter([0]),
                     [True], ['0'], [None], [float('nan')], [float('inf')],
                     [-float('inf')], [1j], [10 ** 400])
        for clase, modo, tf in product(MODELOS, ObjetivoEquity, invalidas):
            with self.subTest(modelo=clase.__name__, modo=modo, tf=tf):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo))
                ctx = modelo._build_model(0, False)
                antes = (ctx.lp.NumVariables(), ctx.lp.NumConstraints())
                with self.assertRaises(ValueError):
                    modelo._estrategia.aplicar(ctx.lp, ctx.EQ, ctx.N, None, tf, False)
                self.assertEqual(antes, (ctx.lp.NumVariables(), ctx.lp.NumConstraints()))
                with self.assertRaises(ValueError):
                    modelo.solve([], tf)
        # Un valor inválido al final tampoco debe dejar un primer piso añadido.
        modelo = configurar(MODELOS[0], EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.FINAL), n=2)
        ctx = modelo._build_model(0, False)
        antes = (ctx.lp.NumVariables(), ctx.lp.NumConstraints())
        with self.assertRaises(ValueError):
            modelo._estrategia.aplicar(ctx.lp, ctx.EQ, 2, None, [0, float('nan')], False)
        self.assertEqual(antes, (ctx.lp.NumVariables(), ctx.lp.NumConstraints()))

    def test_horizonte_invalido_y_secuencia_valida(self):
        for modo in ObjetivoEquity:
            estrategia = EstrategiaMaximizarEquityConTrayectoriaFallo(modo)
            for n in (0, -1, True, 1.5, '1', None):
                with self.subTest(modo=modo, n=n):
                    lp = pywraplp.Solver.CreateSolver('SCIP')
                    with self.assertRaises(ValueError):
                        estrategia.aplicar(lp, {}, n, None, [], False)
                    self.assertEqual((lp.NumVariables(), lp.NumConstraints()), (0, 0))
            for clase in MODELOS:
                modelo = configurar(clase, estrategia)
                r = resolver_observando(modelo, tf=(-5.6,))
                self.comprobar(modelo, r, 0, modo, [-5.6])

    def test_repeticion_y_optimos_alternativos(self):
        for clase, modo in product(MODELOS, ObjetivoEquity):
            with self.subTest(modelo=clase.__name__, modo=modo):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo),
                                    n=2, previas=posiciones())
                pendientes = [(p.ticket, p.open, p.lots_max) for p in modelo._posiciones_pasadas]
                rs = [resolver_observando(modelo, .30, tf=[-5.6, -2.24]) for _ in range(2)]
                for r in rs:
                    self.comprobar(modelo, r, .30, modo, [-5.6, -2.24])
                self.assertIsNot(rs[0]['ctx'].lp, rs[1]['ctx'].lp)
                self.assertAlmostEqual(rs[0]['ctx'].lp.Objective().Value(),
                                       rs[1]['ctx'].lp.Objective().Value(), delta=TOL)
                self.assertEqual(pendientes, [(p.ticket, p.open, p.lots_max) for p in modelo._posiciones_pasadas])
                # Sin spread ni movimientos, las 121 parejas raíz son óptimas.
                plano = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo),
                                   flat=True, spread=D(0))
                r = resolver_observando(plano, tf=[0])
                self.comprobar(plano, r, 0, modo, [0])
                self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), 0, delta=TOL)


if __name__ == '__main__':
    unittest.main(verbosity=2)
