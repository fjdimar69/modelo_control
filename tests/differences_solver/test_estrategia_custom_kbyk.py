"""Contrato y oráculos independientes para R01..R03/O01 de CustomKbyK."""

from decimal import Decimal as D
from inspect import signature
from itertools import product
import unittest

from ortools.linear_solver import pywraplp

from auditoria_soluciones import comprobar_contabilidad
from test_equivalencia_modelos import MODELOS, TOL, configurar, posiciones, resolver_observando
from lp_model import EstrategiaCustomKbyK
from lp_model.differences_solver_estrategias import (
    EstrategiaCustomKbyK as ClaseModulo, SolverEstrategia,
)
from lp_model.posiciones import CompraPasada


def oraculo_n1(previas, bn, ta, tf):
    """Enumera aperturas y cierres con Decimal, sin usar expresiones LP."""
    mejor = None
    rangos = [range(round(p.lots_max * 100) + 1) for p in previas]
    for buy, sell, *cierres in product(range(11), range(11), *rangos):
        c, v = D(buy) / 100, D(sell) / 100
        a = D(str(bn)) + 88 * c - 112 * v
        f = D(str(bn)) - 112 * c + 88 * v
        for pos, cierre in zip(previas, cierres):
            lot, cerrado = D(str(pos.lots_max)), D(cierre) / 100
            def pnl(bid):
                cambio = (bid - pos.open if isinstance(pos, CompraPasada)
                          else pos.open - bid - D('.00012'))
                return cambio / D('.00001')
            realizado = cerrado * pnl(D('1.25000'))
            a += realizado + (lot - cerrado) * pnl(D('1.25100'))
            f += realizado + (lot - cerrado) * pnl(D('1.24900'))
        if ta is not None and a < D(str(ta[0])):
            continue
        if tf is not None and f < D(str(tf[0])):
            continue
        if mejor is None or f > mejor:
            mejor = f
    return mejor


class TestEstrategiaCustomKbyK(unittest.TestCase):
    def fijo(self, aciertos, fallos, ta=None, tf=None, previas=False, estrategia=None):
        lp = pywraplp.Solver.CreateSolver('SCIP')
        eq = {0: lp.NumVar(100, 100, 'EQ0')}
        for k, (a, f) in enumerate(zip(aciertos, fallos), 1):
            eq[k, 'a'] = lp.NumVar(a, a, f'A{k}')
            eq[k, 'f'] = lp.NumVar(f, f, f'F{k}')
        est = estrategia or EstrategiaCustomKbyK()
        obj = est.aplicar(lp, eq, len(aciertos), ta, tf, previas)
        return lp, eq, obj

    def comprobar(self, modelo, registro, bn, ta, tf):
        self.assertEqual(registro['status'], pywraplp.Solver.OPTIMAL)
        eq = comprobar_contabilidad(self, modelo, registro, bn)
        for k in range(2, registro['ctx'].N + 1):
            self.assertGreaterEqual(eq[k, 'a'], eq[k, 'f'] - TOL)  # R01
        for s, pisos in (('a', ta), ('f', tf)):
            if pisos is not None:
                for k, piso in enumerate(pisos, 1):
                    self.assertGreaterEqual(eq[k, s], piso - TOL)  # R02/R03
        self.assertAlmostEqual(registro['ctx'].lp.Objective().Value(), eq[1, 'f'], delta=TOL)
        self.assertAlmostEqual(registro['par'][1].objetivo, eq[1, 'f'], delta=TOL)
        self.assertEqual(registro['par'][0].uso_trayectorias,
                         {'a': 'suelo' if ta is not None else 'ignorada',
                          'f': 'suelo' if tf is not None else 'ignorada'})
        return eq

    def test_api_y_metadatos_independientes(self):
        self.assertIs(EstrategiaCustomKbyK, ClaseModulo)
        est = EstrategiaCustomKbyK()
        self.assertIsInstance(est, SolverEstrategia)
        self.assertEqual(signature(est.aplicar), signature(EstrategiaCustomKbyK().aplicar))
        self.assertEqual(signature(ClaseModulo.aplicar), signature(SolverEstrategia.aplicar))
        self.assertEqual(len(signature(ClaseModulo).parameters), 0)
        self.assertEqual(est.escenario_trayectoria, 'f')
        copia = est.uso_trayectorias
        copia['a'] = 'alterado'
        self.assertEqual(est.uso_trayectorias, {'a': 'ignorada', 'f': 'ignorada'})

    def test_formulacion_exacta_y_cuatro_combinaciones(self):
        for ta, tf in product((None, [-3, -4, -6]), (None, [5, -5, -7])):
            formulaciones = []
            for previas in (False, True):
                lp, eq, obj = self.fijo([-3, -4, -6], [5, -5, -7], ta, tf, previas)
                esperadas = [({(k, 'a'): 1, (k, 'f'): -1}, 0, lp.infinity()) for k in (2, 3)]
                for s, pisos in (('a', ta), ('f', tf)):
                    if pisos is not None:
                        esperadas.extend(({(k, s): 1}, piso, lp.infinity())
                                         for k, piso in enumerate(pisos, 1))
                self.assertEqual(lp.NumVariables(), 8)
                self.assertEqual(lp.NumConstraints(), len(esperadas) + 1)
                for fila, (coef, lb, ub) in zip(lp.constraints(), esperadas):
                    self.assertEqual((fila.lb(), fila.ub()), (lb, ub))
                    for key, var in eq.items():
                        self.assertEqual(fila.GetCoefficient(var), coef.get(key, 0))
                definicion = lp.constraints()[-1]
                self.assertEqual((definicion.lb(), definicion.ub()), (0, 0))
                self.assertEqual(definicion.GetCoefficient(obj), 1)
                for key, var in eq.items():
                    self.assertEqual(definicion.GetCoefficient(var), -int(key == (1, 'f')))
                self.assertTrue(lp.Objective().maximization())
                self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
                self.assertAlmostEqual(obj.solution_value(), 5, delta=TOL)
                formulaciones.append(lp.ExportModelAsLpFormat(False))
            self.assertEqual(*formulaciones)

    def test_r01_desde_dos_igualdad_y_n1_sin_raiz(self):
        for k in (1, 2):
            fallos = [5, -5, -7]
            fallos[k] = [-3, -4, -6][k] + 1
            lp, _, _ = self.fijo([-3, -4, -6], fallos)
            self.assertEqual(lp.Solve(), pywraplp.Solver.INFEASIBLE)
        lp, _, _ = self.fijo([-3, -4, -6], [5, -4, -6])
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
        lp, _, obj = self.fijo([-2], [4])
        self.assertEqual(lp.NumConstraints(), 1)
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
        self.assertAlmostEqual(obj.solution_value(), 4, delta=TOL)

    def test_r02_r03_detectan_violacion_en_cada_instante(self):
        for s, k in product(('a', 'f'), range(3)):
            pisos = [-3, -4, -6] if s == 'a' else [5, -5, -7]
            pisos[k] += 1
            lp, _, _ = self.fijo([-3, -4, -6], [5, -5, -7],
                                 pisos if s == 'a' else None, pisos if s == 'f' else None)
            self.assertEqual(lp.Solve(), pywraplp.Solver.INFEASIBLE)

    def test_cero_es_suelo_y_none_es_ausencia(self):
        for s in ('a', 'f'):
            lp, _, _ = self.fijo([-1], [-1])
            self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
            lp, _, _ = self.fijo([-1], [-1], [0] if s == 'a' else None,
                                 [0] if s == 'f' else None)
            self.assertEqual(lp.Solve(), pywraplp.Solver.INFEASIBLE)

    def test_o01_distingue_fallo_inicial_de_suma_y_ponderacion(self):
        lp = pywraplp.Solver.CreateSolver('SCIP')
        x = lp.BoolVar('eleccion')
        eq = {0: lp.NumVar(0, 0, 'EQ0')}
        for k in (1, 2):
            eq[k, 'a'] = lp.NumVar(100, 100, f'A{k}')
            eq[k, 'f'] = lp.NumVar(0, 100, f'F{k}')
        lp.Add(eq[1, 'f'] == 2 * x)
        lp.Add(eq[2, 'f'] == 100 * (1 - x))
        obj = EstrategiaCustomKbyK().aplicar(lp, eq, 2, None, None, False)
        self.assertEqual(lp.Solve(), pywraplp.Solver.OPTIMAL)
        self.assertAlmostEqual(x.solution_value(), 1, delta=TOL)
        self.assertAlmostEqual(obj.solution_value(), 2, delta=TOL)

    def test_validacion_atomica_de_ambas_trayectorias(self):
        invalidas = ([], [0, 1], '0', b'0', {0: 0}, iter([0]), [True], ['0'],
                     [None], [float('nan')], [float('inf')], [-float('inf')],
                     [1j], [10**400], [D(0)])
        for s in ('a', 'f'):
            for valores in invalidas:
                with self.subTest(s=s, tipo=type(valores)):
                    lp = pywraplp.Solver.CreateSolver('SCIP')
                    est = EstrategiaCustomKbyK()
                    with self.assertRaises(ValueError):
                        est.aplicar(lp, {}, 1, valores if s == 'a' else [0],
                                    valores if s == 'f' else [0], False)
                    self.assertEqual((lp.NumVariables(), lp.NumConstraints()), (0, 0))
                    self.assertEqual(est.uso_trayectorias, {'a': 'ignorada', 'f': 'ignorada'})
        for n in (0, -1, True, 1.5, '1', None):
            lp = pywraplp.Solver.CreateSolver('SCIP')
            with self.assertRaises(ValueError):
                EstrategiaCustomKbyK().aplicar(lp, {}, n, None, None, False)
            self.assertEqual((lp.NumVariables(), lp.NumConstraints()), (0, 0))

    def test_n1_oraculo_decimal_con_y_sin_previas(self):
        for previas, bn, ta, tf in product((False, True), (0, .30),
                                          (None, [0], [.88]), (None, [-2], [0])):
            anteriores = posiciones() if previas else []
            esperado = oraculo_n1(anteriores, bn, ta, tf)
            for clase in MODELOS:
                with self.subTest(modelo=clase.__name__, previas=previas, bn=bn, ta=ta, tf=tf):
                    modelo = configurar(clase, EstrategiaCustomKbyK(), previas=anteriores)
                    r = resolver_observando(modelo, bn, ta=ta, tf=tf)
                    if esperado is None:
                        self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
                        self.assertIsNone(r['par'])
                    else:
                        self.comprobar(modelo, r, bn, ta, tf)
                        self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), float(esperado), delta=TOL)
        self.assertEqual(oraculo_n1([], 0, None, None), D('8.8'))
        self.assertEqual(oraculo_n1([], 0, [.88], None), D('-1.12'))

    def test_n2_equivalencia_suelos_y_contabilidad(self):
        for previas, ta, tf in product((False, True), (None, [0, .88]), (None, [-2, -2])):
            objetivos = []
            for clase in MODELOS:
                modelo = configurar(clase, EstrategiaCustomKbyK(), n=2,
                                    previas=posiciones() if previas else [])
                r = resolver_observando(modelo, .30, ta=ta, tf=tf)
                self.comprobar(modelo, r, .30, ta, tf)
                objetivos.append(r['ctx'].lp.Objective().Value())
            self.assertAlmostEqual(*objetivos, delta=TOL)

    def test_reutilizacion_no_mutacion_y_metadatos_por_llamada(self):
        for clase in MODELOS:
            est = EstrategiaCustomKbyK()
            modelo = configurar(clase, est, n=2, previas=posiciones())
            anteriores = [(p.ticket, p.open, p.lots_max) for p in modelo._posiciones_pasadas]
            registros = []
            for ta, tf in (([0, .88], [-2, -2]), (None, None), ((0, .88), None),
                           (None, (-2, -2)), ([0, .88], [-2, -2])):
                copia_a, copia_f = None if ta is None else list(ta), None if tf is None else list(tf)
                r = resolver_observando(modelo, .30, ta=ta, tf=tf)
                self.comprobar(modelo, r, .30, ta, tf)
                self.assertEqual(None if ta is None else list(ta), copia_a)
                self.assertEqual(None if tf is None else list(tf), copia_f)
                registros.append(r)
            self.assertEqual(len({id(r['ctx'].lp) for r in registros}), len(registros))
            self.assertEqual(registros[0]['ctx'].lp.ExportModelAsLpFormat(False),
                             registros[-1]['ctx'].lp.ExportModelAsLpFormat(False))
            self.assertEqual(registros[0]['par'][0].uso_trayectorias, {'a': 'suelo', 'f': 'suelo'})
            self.assertEqual(registros[1]['par'][0].uso_trayectorias, {'a': 'ignorada', 'f': 'ignorada'})
            self.assertEqual(anteriores, [(p.ticket, p.open, p.lots_max)
                                          for p in modelo._posiciones_pasadas])

    def test_suelos_imposibles_ambos_modelos(self):
        for clase, previas, s, k in product(MODELOS, (False, True), ('a', 'f'), range(2)):
            modelo = configurar(clase, EstrategiaCustomKbyK(), n=2,
                                previas=posiciones() if previas else [])
            pisos = [-999, -999]
            pisos[k] = 10000
            r = resolver_observando(modelo, .30, ta=pisos if s == 'a' else None,
                                    tf=pisos if s == 'f' else None)
            self.assertEqual(r['status'], pywraplp.Solver.INFEASIBLE)
            self.assertIsNone(r['par'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
