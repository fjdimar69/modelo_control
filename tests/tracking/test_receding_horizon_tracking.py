"""SPEC-012B: dobles de contrato y comparación con ambos sistemas reales.

Ejecutar con PYTHONPATH=src;tests;tests/tracking. Los dobles están separados
de la campaña real: esta última no sustituye predictor, solver ni Market.
"""

from contextlib import redirect_stdout
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from io import StringIO
import unittest
from unittest.mock import patch

from back_test.backtest import BackTest
from back_test.backtest_tracking import BackTestTracking
from back_test.serie_velas_simple import SerieVelasSimple
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from mcpa.controlador import ControladorMPC
from mcpa.controlador_tracking import ControladorMPCTracking
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from ortools.linear_solver import pywraplp
from predict_ia import PredictorFijo
from tracking.captura import posicion_snapshot
from tracking.contracts import Action, CandleSnapshot, Event, PriceSnapshot, TrackingExecutionError
from tracking.receding_horizon_tracking import RecedingHorizonTracking
from tracking_fixtures import (P0, R, SPREAD, T0, cierre, ejecutar, posicion,
                               precio, proveedor, resultado)


TOL, LOT_TOL = 1e-6, 1e-8  # SPEC-011A, magnitudes exactas de esta campaña.


def controlador(direccion='SUBE', *, original=False):
    args = (PredictorFijo([direccion] * 5, R, SPREAD), None,
            TrayectoriaFalloPropuesta(
                escalon_user=6., gamma=.5, lotes_max=.1, range_price=.001,
                spread=.00012, pip_size=.00001, escenario='f'),
            5, SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA))
    if original:
        return ControladorMPC(*args, solver_name='SCIP')
    return ControladorMPCTracking(*args, policy=RecedingHorizonTracking(), solver_name='SCIP')


def serie(movimientos=(1, 1), auxiliar=1):
    return SerieVelasSimple(P0, [1, 0] * 5 + list(movimientos) + [auxiliar] * 5,
                           SPREAD, R, T0, 1)


def ejecutar_real(c, movimientos=(1, 1), *, original=False):
    bt = (BackTest if original else BackTestTracking)(serie(movimientos), c, n_historico=10)
    with redirect_stdout(StringIO()), \
         patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI no autorizada')):
        estados = bt.ejecutar()
    return bt, estados


class TestContratosRecedingHorizon(unittest.TestCase):
    def test_r_t01_t02_siempre_plan_nuevo_solo_raiz_tres_llamadas(self):
        c = controlador()
        # Los planes abandonados proponían aperturas futuras: nunca se aplican.
        def futuro(problema, bn):
            return resultado([posicion(k=1, bid=problema.precios_acierto[0].bid)])
        predictor = c._planificador.predictor
        with proveedor([futuro] * 3) as solves, \
             patch.object(predictor, 'predecir', wraps=predictor.predecir) as pred:
            registros = BackTestTracking(serie(), c).ejecutar()
        self.assertEqual((pred.call_count, len(solves), len(registros)), (3, 3, 3))
        self.assertEqual([r.decision.accion for r in registros],
                         [Action.START_PLAN, Action.REOPTIMIZE, Action.REOPTIMIZE])
        self.assertEqual(len({r.plan_despues.vista.id for r in registros}), 3)
        self.assertEqual(len({r.ciclo_despues.id for r in registros}), 3)
        self.assertEqual([p.vista.estado for p in c.planes], ['abandonado', 'abandonado', 'activo'])
        for r in registros:
            self.assertTrue(r.decision.nuevo_ciclo)
            self.assertIsNone(r.decision.umbral)
            self.assertIsNone(r.comprobacion_umbral)
            self.assertEqual(r.plan_despues.vista.nodos_ejecutados, (0,))
            self.assertEqual([f.k for f in r.fases if f.fase == 'nodo_ejecutado'], [0])
            self.assertEqual(r.operaciones, ())
        self.assertEqual(c.market.positions_open, [])

    def test_r_t03_apertura_cierre_parcial_total_y_bn_acumulado(self):
        c = controlador()
        respuestas = [
            resultado([posicion(lots=.03)], pl=-.36, eq=-.36),
            resultado([posicion(k=-1, lots=.03, cierres=(cierre(0, P0, .01),))],
                      pl=-.24, bn=-.12, eq=-.36),
            resultado([posicion(k=-1, lots=.02, cierres=(cierre(0, P0, .02),))],
                      pl=0, bn=-.24, eq=-.36),
        ]
        with proveedor(respuestas) as solves:
            registros = [ejecutar(c, i) for i in range(10, 13)]
        self.assertEqual([bn for _, bn in solves], [0, 0, -.12])
        self.assertEqual([len(p.posiciones_pasadas) for p, _ in solves], [0, 1, 1])
        self.assertEqual([p.posiciones_pasadas[0].lots_max for p, _ in solves[1:]], [.03, .02])
        self.assertEqual([r.despues.bn_acumulado for r in registros], [0, D('-.12'), D('-.36')])
        self.assertEqual([r.operaciones[0].accion for r in registros], ['abrir', 'cerrar', 'cerrar'])
        self.assertEqual([r.operaciones[0].ticket for r in registros], [1, 1, 1])
        for previo, actual in zip(registros, registros[1:]):
            self.assertEqual(actual.antes.abiertas, previo.despues.abiertas)
            self.assertEqual(actual.plan_despues.posiciones_previas, actual.antes.abiertas)
            self.assertEqual(actual.antes.bn_acumulado, previo.despues.bn_acumulado)
        self.assertEqual(c.market.positions_open, [])
        self.assertEqual(len(c.market.positions_closed), 1)

    def test_r_t03_diagnostico_no_condiciona_precio_ni_spread(self):
        for bid, esperado in ((P0 + R, 'a'), (P0 - R, 'f'), (P0 + R / 2, None)):
            with self.subTest(bid=bid):
                c = controlador()
                with proveedor([resultado()] * 2) as solves:
                    a = ejecutar(c)
                    # BID igual, ASK diferente del plan previo.
                    p = PriceSnapshot(bid, bid + SPREAD + D('.00003')).to_price()
                    b = c.ejecutar(11, p, T0 + timedelta(minutes=11), [])
                self.assertEqual(len(solves), 2)
                self.assertEqual(b.rama_anterior_observada, esperado)
                self.assertEqual(b.observacion.evento, Event.UNCLASSIFIED)
                self.assertEqual(b.decision.accion, Action.REOPTIMIZE)
                self.assertNotEqual(a.plan_despues.vista.id, b.plan_despues.vista.id)
                # La clasificación estricta sigue siendo una observación distinta.
                self.assertEqual(replace(b, observacion=replace(b.observacion,
                                 evento=Event.FAILURE)).rama_anterior_observada, 'f')
                self.assertIsNone(replace(b, observacion=replace(b.observacion,
                                  evento=Event.ERROR)).rama_anterior_observada)

    def test_r_t05_prefijo_causal_y_repeticion_limpia(self):
        primeras = []
        ids = []
        for movimientos in ((1, 1), (0, 0), (1, 1)):
            c, datos = controlador(), serie(movimientos, movimientos[-1])
            self.assertEqual((c.market.positions_open, c.market.bn_acumulado), ([], 0))
            with proveedor([resultado()] * 3):
                registros = BackTestTracking(datos, c).ejecutar()
            for r in registros:
                self.assertEqual(r.historial, tuple(CandleSnapshot.of(v)
                                 for v in datos.velas()[r.i - 10:r.i]))
                self.assertTrue(all(v.timestamp < r.timestamp for v in r.historial))
                self.assertEqual(r.precio, PriceSnapshot.of(datos.velas()[r.i - 1].close))
            primeras.append(registros[0])
            ids.append(c.ejecucion_id)
        self.assertEqual(len(set(ids)), 3)
        for b in primeras[1:]:
            a = primeras[0]
            self.assertEqual(a.historial, b.historial)
            self.assertEqual(a.plan_despues.vista.aciertos, b.plan_despues.vista.aciertos)
            self.assertEqual(a.plan_despues.trayectoria_fallo, b.plan_despues.trayectoria_fallo)
            self.assertEqual(a.operaciones, b.operaciones)

    def test_r_t06_error_e_infactibilidad_no_reutilizan_plan_previo(self):
        for respuesta, status in ((None, pywraplp.Solver.INFEASIBLE),
                                  (RuntimeError('fallo inyectado'), pywraplp.Solver.ABNORMAL)):
            with self.subTest(status=status):
                c = controlador()
                with proveedor([resultado()]):
                    anterior = ejecutar(c)
                with proveedor([respuesta], status=status) as solves:
                    with self.assertRaises(TrackingExecutionError) as err:
                        ejecutar(c, 11, P0 + R)
                r = err.exception.record
                self.assertEqual(len(solves), 1)
                self.assertTrue(c.detenido)
                self.assertIsNotNone(r.error)
                self.assertEqual(r.operaciones, ())
                self.assertNotEqual(r.plan_despues.vista.id, anterior.plan_despues.vista.id)
                self.assertIsNone(r.plan_despues.resultado)
                self.assertEqual(r.plan_despues.status_solver, status)
                self.assertEqual(c.planes[0].vista.estado, 'abandonado')
                with self.assertRaises(RuntimeError):
                    ejecutar(c, 12, P0 + 2 * R)


class TestComparacionReal(unittest.TestCase):
    def comparar_posiciones(self, originales, nuevas, tickets):
        self.assertEqual(len(originales), len(nuevas))
        for a, b in zip(originales, nuevas):
            a = posicion_snapshot(a)
            self.assertEqual(tickets[a.ticket], b.ticket)
            self.assertEqual((a.tipo, a.open, a.open_time), (b.tipo, b.open, b.open_time))
            for campo in ('lots', 'lots_open'):
                self.assertAlmostEqual(float(getattr(a, campo)), float(getattr(b, campo)), delta=LOT_TOL)
            self.assertEqual(len(a.closes), len(b.closes))
            for x, y in zip(a.closes, b.closes):
                self.assertEqual((x.close, x.close_time), (y.close, y.close_time))
                self.assertAlmostEqual(float(x.lots), float(y.lots), delta=LOT_TOL)

    def comparar_ciclo(self, e, r, tickets):
        self.assertIsNone(r.error)
        self.assertEqual((e.instante, e.indice_logico, e.timestamp),
                         (r.i, r.indice_logico, r.timestamp))
        self.assertEqual(PriceSnapshot.of(e.precio_actual), r.precio)
        self.assertEqual(tuple(CandleSnapshot.of(v) for v in e.historial), r.historial)
        self.assertEqual(e.rama_anterior_observada, r.rama_anterior_observada)
        p = r.plan_despues
        self.assertEqual(e.status_solver, p.status_solver)
        self.assertEqual(p.status_solver, pywraplp.Solver.OPTIMAL)
        self.assertIsNone(p.trayectoria_acierto)
        self.assertIsNone(e.trayectoria_acierto)
        self.assertEqual(tuple(e.trayectoria_fallo), p.trayectoria_fallo)
        for campo in ('precio_inicial', 'precios_acierto', 'precios_fallo'):
            a, b = getattr(e.problema, campo), getattr(p.problema, campo)
            if campo == 'precio_inicial':
                self.assertEqual(PriceSnapshot.of(a), PriceSnapshot.of(b))
            else:
                self.assertEqual(tuple(PriceSnapshot.of(x) for x in a),
                                 tuple(PriceSnapshot.of(x) for x in b))
        for campo in ('trayectoria_acierto', 'trayectoria_fallo', 'uso_trayectorias'):
            self.assertEqual(getattr(e.problema, campo), getattr(p.problema, campo))
        self.assertEqual(len(e.problema.posiciones_pasadas), len(p.problema.posiciones_pasadas))
        for a, b in zip(e.problema.posiciones_pasadas, p.problema.posiciones_pasadas):
            self.assertIs(type(a), type(b))
            self.assertEqual(tickets[a.ticket], b.ticket)
            # Nombre/ticket pertenecen a la instancia; resto de datos del problema sí se compara.
            self.assertEqual(a.open, b.open)
            self.assertAlmostEqual(a.lots_max, b.lots_max, delta=LOT_TOL)
        self.comparar_posiciones(e.posiciones_abiertas, r.antes.abiertas, tickets)
        self.assertEqual(len(e.operaciones), len(r.operaciones))
        for a, b in zip(e.operaciones, r.operaciones):
            if a.accion == 'abrir':
                self.assertNotIn(a.ticket, tickets)
                self.assertNotIn(b.ticket, tickets.values())
                tickets[a.ticket] = b.ticket
            self.assertEqual(tickets[a.ticket], b.ticket)
            self.assertEqual((a.accion, a.tipo, a.precio, a.timestamp),
                             (b.accion, b.tipo, b.precio, b.timestamp))
            self.assertAlmostEqual(float(a.lotes), float(b.lotes), delta=LOT_TOL)
        self.comparar_posiciones(e.posiciones_despues, r.despues.abiertas, tickets)
        for a, b in ((e.pl_antes_operar, r.antes.magnitudes.pl),
                     (e.eq_antes_operar, r.antes.magnitudes.eq),
                     (e.bn_acumulado_antes, r.antes.magnitudes.bn_acumulado),
                     (e.pl_despues_operar, r.despues.magnitudes.pl),
                     (e.eq_despues_operar, r.despues.magnitudes.eq),
                     (e.bn_acumulado_despues, r.despues.magnitudes.bn_acumulado),
                     (e.resultado.objetivo, p.resultado.objetivo),
                     (e.resultado.pl0, p.resultado.pl0),
                     (e.resultado.bn0, p.resultado.bn0),
                     (e.resultado.eq0, p.resultado.eq0)):
            self.assertAlmostEqual(a, b, delta=TOL)
        self.assertEqual(p.posiciones_previas, r.antes.abiertas)
        self.assertAlmostEqual(p.bn_inicial, float(r.antes.bn_acumulado), delta=TOL)
        self.assertEqual(p.vista.nodos_ejecutados, (0,))

    def test_r_t04_ocho_pares_reales_24_ciclos_por_sistema(self):
        # Reutiliza las comprobaciones independientes de 011A sin editar sus tests.
        from backtest import test_backtest_three_steps as referencia
        verificador = referencia.TestBacktestReal()
        total = 0
        evidencia = []  # Conservar ambos sistemas y sus DTO reales durante la campaña.
        primeras = {}
        for direccion in ('SUBE', 'BAJA'):
            for camino in ((1, 1), (1, 0), (0, 1), (0, 0)):
                with self.subTest(predictor=direccion, camino=camino):
                    viejo, nuevo = controlador(direccion, original=True), controlador(direccion)
                    self.assertIsNot(viejo.market, nuevo.market)
                    bt, estados = ejecutar_real(viejo, camino, original=True)
                    tracking, registros = ejecutar_real(nuevo, camino)
                    evidencia.append((bt, viejo, tracking, nuevo))
                    self.assertEqual((len(estados), len(registros)), (3, 3))
                    verificador.comprobar_escenario(bt, viejo, camino, direccion)
                    tickets = {}
                    for e, r in zip(estados, registros):
                        self.comparar_ciclo(e, r, tickets)
                    self.assertEqual(len(nuevo.ciclos), 3)
                    self.assertEqual(len(nuevo.planes), 3)
                    self.assertEqual(len({r.plan_despues.vista.id for r in registros}), 3)
                    self.assertEqual(len({r.ciclo_despues.id for r in registros}), 3)
                    for previo, actual in zip(registros, registros[1:]):
                        self.assertEqual(actual.antes.abiertas, previo.despues.abiertas)
                        self.assertEqual(actual.antes.bn_acumulado, previo.despues.bn_acumulado)
                    self.comparar_posiciones(viejo.market.positions_closed,
                                            registros[-1].despues.cerradas, tickets)
                    # R-05 es oráculo observado, nunca una restricción del optimizador.
                    self.assertEqual(len(registros[0].operaciones), 1)
                    op = registros[0].operaciones[0]
                    self.assertEqual((op.accion, op.tipo),
                                     ('abrir', 'compra' if direccion == 'SUBE' else 'venta'))
                    self.assertAlmostEqual(float(op.lotes), .01, delta=LOT_TOL)
                    self.assertAlmostEqual(registros[0].despues.magnitudes.eq, -.12, delta=TOL)
                    self.assertTrue(all(not r.operaciones for r in registros[1:]))
                    aciertos = sum(m == (1 if direccion == 'SUBE' else 0) for m in camino)
                    self.assertAlmostEqual(registros[-1].despues.magnitudes.eq,
                                           2 * aciertos - 2.12, delta=TOL)
                    self.assertEqual(registros[-1].despues.bn_acumulado, 0)
                    self.assertEqual(len(nuevo.market.positions_open), 1)
                    self.assertEqual(nuevo.market.positions_closed, [])
                    # Futuros distintos con idéntico prefijo no alteran la primera decisión real.
                    if direccion in primeras:
                        a = primeras[direccion]
                        self.assertEqual(a.historial, registros[0].historial)
                        self.assertEqual(a.operaciones, registros[0].operaciones)
                        self.assertAlmostEqual(a.plan_despues.resultado.objetivo,
                                               registros[0].plan_despues.resultado.objetivo, delta=TOL)
                    primeras[direccion] = registros[0]
                    total += len(registros)
                    print(f'012B {direccion} {camino}: 3 ciclos equivalentes; '
                          f'EQ final={registros[-1].despues.magnitudes.eq:.2f}', flush=True)
        self.assertEqual(total, 24)
        self.assertEqual(len(evidencia), 8)

    def test_r_t05_repeticion_real_desde_estado_limpio(self):
        registros = []
        controladores = []
        for _ in range(2):
            c = controlador()
            self.assertEqual((c.market.positions_open, c.market.bn_acumulado), ([], 0))
            _, r = ejecutar_real(c, ())  # Un instante completo, N=5 real.
            registros.append(r[0])
            controladores.append(c)
        a, b = registros
        self.assertNotEqual(a.ejecucion_id, b.ejecucion_id)
        self.assertIsNot(controladores[0].market, controladores[1].market)
        self.assertEqual(a.antes, b.antes)
        self.assertEqual(a.despues, b.despues)
        self.assertEqual(a.operaciones, b.operaciones)
        self.assertAlmostEqual(a.plan_despues.resultado.objetivo,
                               b.plan_despues.resultado.objetivo, delta=TOL)


if __name__ == '__main__':
    unittest.main()
