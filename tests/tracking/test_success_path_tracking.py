"""SPEC-012C: fixtures de contrato separados de integraciones con solver real."""

from contextlib import contextmanager
from decimal import Decimal as D
import unittest
from unittest.mock import patch

from back_test.backtest_tracking import BackTestTracking
from back_test.serie_velas_simple import SerieVelasSimple
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from lp_model.differences_solver import DifferencesSolver
from lp_model.posiciones import CompraPasada
from lp_model.resultado import MagnitudesEscenario, PosicionResultado
from mcpa.controlador_tracking import ControladorMPCTracking
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from ortools.linear_solver import pywraplp
from predict_ia import PredictorFijo
from tracking.contracts import Action, CandleSnapshot, Event, PriceSnapshot, TrackingExecutionError
from tracking.success_path_tracking import SuccessPathTracking
from tracking_fixtures import (P0, R, SPREAD, T0, cierre, ejecutar, posicion,
                               precio, proveedor, resultado)
from test_tracking_execution import plan_dos_nodos


TOL = 1e-6
Q = D('.00001')


def controlador(direccion='SUBE', n=5):
    return ControladorMPCTracking(
        PredictorFijo([direccion] * n, R, SPREAD), None, TrayectoriaFalloPropuesta(),
        n, SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
        SuccessPathTracking())


def serie(movimientos, n=5, auxiliar=1):
    return SerieVelasSimple(P0, [1, 0] * 5 + list(movimientos) + [auxiliar] * n,
                           SPREAD, R, T0, 1)


def mantener(problema, bn):
    """Doble sin órdenes nuevas; conserva inventario y contabilidad calculada a mano."""
    posiciones = []
    pl = D(0)
    for p in problema.posiciones_pasadas:
        tipo = 'compra' if isinstance(p, CompraPasada) else 'venta'
        posiciones.append(PosicionResultado(tipo, -1, None, p.open, p.lots_max, ()))
        diferencia = (problema.precio_inicial.bid - p.open if tipo == 'compra'
                      else p.open - problema.precio_inicial.ask)
        pl += D(str(p.lots_max)) * diferencia / Q
    return resultado(posiciones, pl=float(pl), eq=float(pl) + bn, n=problema.n)


def plan_terminal(n):
    """La raíz abre BUY y ambos nodos terminales proponen cerrarlo."""
    magnitudes = {(k, 'a'): MagnitudesEscenario(k - .12, 0, k - .12)
                  for k in range(1, n)}
    magnitudes[n, 'a'] = MagnitudesEscenario(0, n - .12, n - .12)
    magnitudes[n, 'f'] = MagnitudesEscenario(0, n - 2.12, n - 2.12)
    return resultado([
        posicion(cierres=(cierre(n, P0 + n * R, .01),
                           cierre(n, P0 + (n - 2) * R, .01, 'f'))),
    ], pl=-.12, eq=-.12, n=n, magnitudes=magnitudes)


def plan_varias_posiciones():
    # En k2 quedan dos tickets de .01 y BN=1.64. En k3f el plan propone
    # liquidarlos y abrir otro SELL: ese contrafactual NO se ejecuta.
    return resultado([
        posicion(lots=.03, cierres=(cierre(1, P0 + R, .01),
                                    cierre(2, P0 + 2 * R, .01),
                                    cierre(1, P0 - R, .03, 'f'),
                                    cierre(3, P0 + R, .01, 'f'))),
        posicion('venta', k=1, lots=.02, bid=P0 + R,
                 cierres=(cierre(2, P0 + 2 * R + SPREAD, .01),
                          cierre(3, P0 + R + SPREAD, .01, 'f'))),
        posicion('venta', k=3, lots=.01, bid=P0 + R, rama='f'),
    ], pl=-.36, eq=-.36, magnitudes={
        (1, 'a'): MagnitudesEscenario(1.52, .88, 2.40),
        (2, 'a'): MagnitudesEscenario(.76, .76, 2.40),
        (3, 'f'): MagnitudesEscenario(-.12, .76, 2.28),
    })


@contextmanager
def contadores(c, *, real=False):
    """Observar APIs reales, sin reemplazar decisiones ni resultados del solver."""
    predictor = c._planificador.predictor
    generador = c._planificador.generadores[1]
    solves = []
    solve_original = DifferencesSolver.solve

    def resolver(obj, *args, **kwargs):
        respuesta = solve_original(obj, *args, **kwargs)
        solves.append(respuesta)
        return respuesta

    with patch.object(predictor, 'predecir', wraps=predictor.predecir) as pred, \
         patch.object(generador, 'calcular', wraps=generador.calcular) as trayectoria:
        if real:
            with patch.object(DifferencesSolver, 'solve', resolver):
                yield pred, trayectoria, solves
        else:
            yield pred, trayectoria, solves


class TestContratosSuccessPath(unittest.TestCase):
    def test_s_t01_una_optimizacion_raiz_y_dos_aciertos(self):
        c = controlador()
        res = resultado()
        with proveedor([res]) as solves, contadores(c) as (pred, tf, _):
            registros = BackTestTracking(serie([1, 1]), c).ejecutar()
        self.assertEqual((len(solves), pred.call_count, tf.call_count), (1, 1, 1))
        self.assertEqual([r.plan_despues.vista.k for r in registros], [0, 1, 2])
        self.assertEqual([r.decision.accion for r in registros],
                         [Action.START_PLAN, Action.EXECUTE_NODE, Action.EXECUTE_NODE])
        self.assertEqual(len(c.ciclos), 1)
        self.assertEqual(len(c.planes), 1)
        for r in registros:
            self.assertIs(r.plan_despues.resultado, res)
            self.assertIs(r.plan_despues.problema, solves[0][0])
            self.assertEqual(r.plan_despues.vista.id, registros[0].plan_despues.vista.id)
            self.assertEqual(r.ciclo_despues.id, registros[0].ciclo_despues.id)
            self.assertIsNone(r.comprobacion_umbral)
        self.assertEqual(c.planes[0].vista.nodos_ejecutados, (0, 1, 2))

    def test_s_t02_fallo_k1_no_ejecuta_cierre_de_fallo(self):
        c = controlador()
        res = resultado([posicion(cierres=(cierre(1, P0 - R, .01, 'f'),))],
                        pl=-.12, eq=-.12,
                        magnitudes={(1, 'f'): MagnitudesEscenario(0, -1.12, -1.12)})
        with proveedor([res, mantener]) as solves, contadores(c) as (pred, tf, _):
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 - R)
        self.assertEqual((len(solves), pred.call_count, tf.call_count), (2, 2, 2))
        self.assertEqual(b.observacion.evento, Event.FAILURE)
        self.assertEqual(b.observacion.k, 1)
        self.assertEqual(b.decision.accion, Action.REOPTIMIZE)
        self.assertEqual(b.operaciones, ())
        self.assertEqual(b.antes.abiertas, a.despues.abiertas)
        self.assertEqual(b.despues.abiertas, a.despues.abiertas)
        self.assertEqual(b.despues.bn_acumulado, 0)
        self.assertEqual(b.plan_despues.vista.origen_i, 11)
        self.assertEqual(b.plan_despues.vista.nodos_ejecutados, (0,))
        self.assertEqual(c.planes[0].vista.estado, 'abandonado')
        self.assertEqual(c.ciclos[0].estado, 'terminado')
        self.assertEqual(len(c.market.positions_open), 1)

    def test_s_t03_t08_dos_aciertos_fallo_k3_varias_posiciones_bn_real(self):
        c = controlador()
        with proveedor([plan_varias_posiciones(), mantener]) as solves:
            registros = [ejecutar(c, 10 + k, bid)
                         for k, bid in enumerate((P0, P0 + R, P0 + 2 * R, P0 + R))]
        a, b, d, f = registros
        self.assertEqual(len(solves), 2)
        self.assertEqual([o.accion for o in b.operaciones], ['cerrar', 'abrir'])
        self.assertEqual([o.accion for o in d.operaciones], ['cerrar', 'cerrar'])
        self.assertEqual([(p.ticket, p.lots_open) for p in d.despues.abiertas],
                         [(1, D('.01')), (2, D('.01'))])
        self.assertEqual(d.despues.bn_acumulado, D('1.64'))
        self.assertEqual(f.observacion.evento, Event.FAILURE)
        self.assertEqual(f.observacion.k, 3)
        self.assertEqual(f.operaciones, ())
        self.assertEqual(f.despues.abiertas, d.despues.abiertas)
        self.assertEqual(f.plan_despues.posiciones_previas, d.despues.abiertas)
        problema, bn = solves[1]
        self.assertAlmostEqual(bn, 1.64, delta=TOL)
        self.assertEqual([(p.ticket, p.lots_max) for p in problema.posiciones_pasadas],
                         [(1, .01), (2, .01)])
        # S-04: fases distintas. El LP de fallo incluye operaciones no realizadas.
        self.assertAlmostEqual(f.antes.magnitudes.eq, 2.40, delta=TOL)
        self.assertAlmostEqual(f.plan_antes.resultado.eq(3, 'f'), 2.28, delta=TOL)
        self.assertNotEqual(f.antes.magnitudes.eq, f.plan_antes.resultado.eq(3, 'f'))
        self.assertEqual(f.despues.bn_acumulado, D('1.64'))
        self.assertNotEqual(f.plan_despues.vista.id, a.plan_despues.vista.id)
        with self.assertRaisesRegex(ValueError, 'invalidado'):
            c._ejecutor.ejecutar_nodo(d.plan_despues, 3, precio(P0 + 3 * R), T0,
                                     c.market, None)

    def comprobar_terminal(self, n, fallo):
        c = controlador(n=n)
        bids = [P0 + k * R for k in range(n)] + [P0 + (n - 2 if fallo else n) * R]
        with proveedor([plan_terminal(n), mantener]) as solves, contadores(c) as (pred, tf, _):
            registros = [ejecutar(c, 10 + k, bid) for k, bid in enumerate(bids)]
        self.assertEqual((len(solves), pred.call_count, tf.call_count), (2, 2, 2))
        ultimo = registros[-1]
        self.assertEqual(ultimo.i, 10 + n)
        self.assertEqual(ultimo.observacion.k, n)
        self.assertEqual(ultimo.observacion.evento, Event.FAILURE if fallo else Event.SUCCESS)
        self.assertEqual(ultimo.decision.accion, Action.REOPTIMIZE)
        self.assertEqual(ultimo.plan_antes.vista.nodos_ejecutados, tuple(range(n)))
        self.assertEqual(c.planes[0].vista.nodos_ejecutados, tuple(range(n)))
        self.assertEqual(ultimo.plan_despues.vista.origen_i, 10 + n)
        self.assertEqual(ultimo.plan_despues.vista.nodos_ejecutados, (0,))
        self.assertNotEqual(ultimo.ciclo_antes.id, ultimo.ciclo_despues.id)
        self.assertEqual(ultimo.operaciones, ())  # Ni PNa/PNf ni cierre artificial.
        self.assertEqual([fase.k for fase in ultimo.fases if fase.fase == 'aplicacion'], [0])
        self.assertEqual(sum(len(r.operaciones) for r in registros), 1)
        self.assertEqual(ultimo.despues.bn_acumulado, 0)
        self.assertEqual(c.market.positions_open[0].lots_open, D('.01'))
        self.assertEqual(len(c.ciclos), 2)
        self.assertEqual(len(c.planes), 2)

    def test_s_t04_ultimo_acierto_omite_pna_y_reoptimiza_mismo_i(self):
        self.comprobar_terminal(5, False)

    def test_s_t05_fallo_kN_no_ejecuta_pnf(self):
        self.comprobar_terminal(5, True)

    def test_s_t06_n1_sin_nodos_intermedios_ni_doble_ejecucion(self):
        for fallo in (False, True):
            with self.subTest(fallo=fallo):
                self.comprobar_terminal(1, fallo)

    def test_s_t07_aperturas_y_cierres_parciales_totales_en_aciertos(self):
        c = controlador()
        with proveedor([plan_dos_nodos()]) as solves:
            registros = [ejecutar(c, 10 + k, P0 + k * R) for k in range(3)]
        self.assertEqual(len(solves), 1)
        self.assertEqual([(p.ticket, p.lots_open) for p in registros[1].despues.abiertas],
                         [(1, D('.01')), (2, D('.01'))])
        self.assertEqual([o.ticket for o in registros[2].operaciones], [1, 2])
        self.assertEqual(c.market.positions_open, [])
        self.assertEqual([p.ticket for p in c.market.positions_closed], [1, 2])
        self.assertEqual(registros[-1].despues.bn_acumulado, D('1.64'))
        self.assertTrue(all(not v.activa for v in c.planes[0].vista.vinculos))
        for k, r in enumerate(registros):
            plan = r.plan_despues.resultado
            esperado = (plan.pl0, plan.bn0, plan.eq0) if k == 0 else (
                plan.pl(k, 'a'), plan.bn(k, 'a'), plan.eq(k, 'a'))
            self.assertAlmostEqual(r.despues.magnitudes.pl, esperado[0], delta=TOL)
            self.assertAlmostEqual(float(r.despues.bn_acumulado-r.antes.bn_acumulado), esperado[1], delta=TOL)
            self.assertAlmostEqual(r.despues.magnitudes.eq, esperado[2], delta=TOL)

    def test_s_t09_fuera_del_arbol_no_se_convierte_en_fallo(self):
        c = controlador()
        with proveedor([resultado()]) as solves:
            ejecutar(c)
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0 + R / 2)
        r = err.exception.record
        self.assertEqual(len(solves), 1)
        self.assertEqual(r.observacion.evento, Event.ERROR)
        self.assertIsNone(r.decision)
        self.assertEqual(r.operaciones, ())
        self.assertIn('fuera del árbol', r.error)
        self.assertTrue(c.detenido)
        with self.assertRaises(RuntimeError):
            ejecutar(c, 12, P0 + R)

    def test_s_t09_infactibilidad_y_error_tras_fallo_no_reutilizan_resultado(self):
        for respuesta, status in ((None, pywraplp.Solver.INFEASIBLE),
                                  (RuntimeError('solver inyectado'), pywraplp.Solver.ABNORMAL)):
            with self.subTest(status=status):
                c = controlador()
                with proveedor([resultado()]):
                    a = ejecutar(c)
                with proveedor([respuesta], status=status) as solves:
                    with self.assertRaises(TrackingExecutionError) as err:
                        ejecutar(c, 11, P0 - R)
                r = err.exception.record
                self.assertEqual(len(solves), 1)
                self.assertNotEqual(r.plan_despues.vista.id, a.plan_despues.vista.id)
                self.assertEqual(r.plan_despues.status_solver, status)
                self.assertIsNone(r.plan_despues.resultado)
                self.assertEqual(r.operaciones, ())
                self.assertTrue(c.detenido)
                with self.assertRaises(RuntimeError):
                    ejecutar(c, 12)

    def test_s_t10_causalidad_repeticion_e_independencia(self):
        primeras, ids, planes = [], set(), set()
        for movimientos in ((1, 1), (0, 0), (1, 1)):
            c, datos = controlador(), serie(movimientos, auxiliar=movimientos[-1])
            self.assertEqual((c.market.positions_open, c.market.bn_acumulado), ([], 0))
            with proveedor([resultado()] * 3):
                registros = BackTestTracking(datos, c).ejecutar()
            for r in registros:
                self.assertEqual(r.historial, tuple(CandleSnapshot.of(v)
                                 for v in datos.velas()[r.i - 10:r.i]))
                self.assertTrue(all(v.timestamp < r.timestamp for v in r.historial))
                self.assertEqual(r.precio, PriceSnapshot.of(datos.velas()[r.i - 1].close))
            self.assertNotIn(c.ejecucion_id, ids)
            ids.add(c.ejecucion_id)
            nuevos = {p.vista.id for p in c.planes}
            self.assertFalse(planes & nuevos)
            planes.update(nuevos)
            primeras.append(registros[0])
        for r in primeras[1:]:
            self.assertEqual(primeras[0].historial, r.historial)
            self.assertEqual(primeras[0].plan_despues.vista.aciertos, r.plan_despues.vista.aciertos)
            self.assertEqual(primeras[0].plan_despues.trayectoria_fallo, r.plan_despues.trayectoria_fallo)
            self.assertEqual(primeras[0].operaciones, r.operaciones)


class TestIntegracionSuccessPath(unittest.TestCase):
    def comprobar_real(self, direccion, movimientos, n, esperadas):
        c = controlador(direccion, n)
        bt = BackTestTracking(serie(movimientos, n), c)
        with contadores(c, real=True) as (pred, tf, solves), \
             patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')):
            registros = bt.ejecutar()
        self.assertEqual((pred.call_count, tf.call_count, len(solves)),
                         (len(esperadas), len(esperadas), len(esperadas)))
        self.assertEqual([r.indice_logico for r in registros if r.decision.accion != Action.EXECUTE_NODE],
                         esperadas)
        self.assertEqual(len(registros), len(movimientos) + 1)
        signo = 1 if direccion == 'SUBE' else -1
        for j, r in enumerate(registros):
            self.assertIsNone(r.error)
            self.assertEqual(r.i, 10 + j)
            self.assertEqual(r.plan_despues.status_solver, pywraplp.Solver.OPTIMAL)
            p = r.plan_despues
            self.assertIsNone(p.trayectoria_acierto)
            self.assertIsNone(p.problema.trayectoria_acierto)
            self.assertEqual(len(p.vista.aciertos), n)
            if j:
                self.assertEqual(r.observacion.evento,
                                 Event.SUCCESS if movimientos[j-1] == (1 if signo == 1 else 0)
                                 else Event.FAILURE)
                self.assertEqual(r.antes.abiertas, registros[j-1].despues.abiertas)
                self.assertEqual(r.antes.bn_acumulado, registros[j-1].despues.bn_acumulado)
            if r.decision.accion == Action.EXECUTE_NODE:
                self.assertEqual(p.vista.id, r.plan_antes.vista.id)
                self.assertEqual(r.ciclo_despues.id, r.ciclo_antes.id)
                k = p.vista.k
                self.assertAlmostEqual(r.despues.magnitudes.pl, p.resultado.pl(k, 'a'), delta=TOL)
                self.assertAlmostEqual(float(r.despues.bn_acumulado-r.antes.bn_acumulado),
                                       p.resultado.bn(k, 'a'), delta=TOL)
                self.assertAlmostEqual(r.despues.magnitudes.eq, p.resultado.eq(k, 'a'), delta=TOL)
            else:
                self.assertEqual(p.vista.nodos_ejecutados, (0,))
                self.assertEqual(p.posiciones_previas, r.antes.abiertas)
                self.assertAlmostEqual(p.bn_inicial, float(r.antes.bn_acumulado), delta=TOL)
                respuesta = solves[esperadas.index(j)]
                self.assertIs(p.problema, respuesta[0])
                self.assertIs(p.resultado, respuesta[1])
        self.assertEqual(len(c.planes), len(esperadas))
        self.assertEqual(len(c.ciclos), len(esperadas))
        self.assertEqual(tuple(p.ticket for p in c.market.positions_open),
                         tuple(p.ticket for p in registros[-1].despues.abiertas))
        operaciones_intermedias = sum(len(r.operaciones) for r in registros
                                     if r.decision.accion == Action.EXECUTE_NODE)
        print(f'012C real {direccion} N={n} movimientos={tuple(movimientos)}: '
              f'{len(registros)} instantes, optimizaciones={esperadas}, '
              f'operaciones intermedias={operaciones_intermedias}', flush=True)
        return c, registros

    def test_s_t11_horizonte_completo_alcista_y_bajista(self):
        for direccion, acierto in (('SUBE', 1), ('BAJA', 0)):
            with self.subTest(direccion=direccion):
                c, r = self.comprobar_real(direccion, [acierto] * 6, 5, [0, 5])
                self.assertEqual(c.planes[0].vista.nodos_ejecutados, (0, 1, 2, 3, 4))
                self.assertEqual(r[5].observacion.k, 5)
                self.assertEqual(r[5].plan_despues.vista.k, 0)
                self.assertEqual(r[6].plan_despues.vista.k, 1)

    def test_s_t11_fallos_reales_k1_k3_kN_en_ambos_sentidos(self):
        for direccion, acierto in (('SUBE', 1), ('BAJA', 0)):
            for k in (1, 3, 5):
                with self.subTest(direccion=direccion, k=k):
                    _, r = self.comprobar_real(direccion, [acierto] * (k-1) + [1-acierto],
                                              5, [0, k])
                    self.assertEqual(r[-1].observacion.k, k)
                    self.assertEqual(r[-1].observacion.evento, Event.FAILURE)

    def test_s_t06_n1_real_acierto_y_fallo(self):
        for direccion, acierto in (('SUBE', 1), ('BAJA', 0)):
            for movimiento in (acierto, 1-acierto):
                with self.subTest(direccion=direccion, movimiento=movimiento):
                    c, r = self.comprobar_real(direccion, [movimiento], 1, [0, 1])
                    self.assertTrue(all(p.vista.nodos_ejecutados == (0,) for p in c.planes))
                    self.assertTrue(all(x.decision.accion != Action.EXECUTE_NODE for x in r))

    def test_s_t10_repeticion_real_limpia(self):
        ejecuciones = [self.comprobar_real('SUBE', [], 5, [0]) for _ in range(2)]
        a, b = [r[0] for _, r in ejecuciones]
        self.assertNotEqual(a.ejecucion_id, b.ejecucion_id)
        self.assertIsNot(ejecuciones[0][0].market, ejecuciones[1][0].market)
        self.assertEqual(a.antes, b.antes)
        self.assertEqual(a.despues, b.despues)
        self.assertEqual(a.operaciones, b.operaciones)
        self.assertAlmostEqual(a.plan_despues.resultado.objetivo,
                               b.plan_despues.resultado.objetivo, delta=TOL)


if __name__ == '__main__':
    unittest.main()
