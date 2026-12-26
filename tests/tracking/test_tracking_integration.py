from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from back_test.backtest_tracking import BackTestTracking
from back_test.serie_velas_simple import SerieVelasSimple
from lp_model.differences_solver import DifferencesSolver
from ortools.linear_solver import pywraplp
from tracking.captura import dibujar_evolucion, dibujar_plan
from tracking.contracts import Event, TrackingExecutionError
from tracking_fixtures import (P0, R, SPREAD, T0, controlador, ejecutar, inicio,
                               nodo, precio, proveedor, replan, resultado)


def serie(movimientos, auxiliar=1):
    return SerieVelasSimple(P0, [1, 0] * 5 + list(movimientos) + [auxiliar] * 5,
                           SPREAD, R, T0, 1)


def pl_manual(posiciones, p):
    return sum((pos.lots_open * ((p.bid - pos.open) if pos.tipo == 'compra'
                                else (pos.open - p.ask)) / D('.00001')
                for pos in posiciones), D(0))


def bn_manual(mercado):
    return sum((c.lots * ((c.close - p.open) if p.tipo == 'compra' else (p.open - c.close))
                / D('.00001') for p in mercado.abiertas + mercado.cerradas
                for c in p.closes), D(0))


class TestIntegracionTracking(unittest.TestCase):
    def test_a_t07_08_plan_real_n5_seis_observaciones_y_dibujo_sin_resolver(self):
        import matplotlib.pyplot as plt
        c = controlador([inicio()] + [nodo(k) for k in range(1, 6)])
        datos = serie([1] * 5)
        bt = BackTestTracking(datos, c)
        solves = []
        original = DifferencesSolver.solve

        def resolver(obj, *args, **kwargs):
            respuesta = original(obj, *args, **kwargs)
            solves.append(respuesta)
            return respuesta

        with patch.object(DifferencesSolver, 'solve', resolver), \
             patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')):
            registros = bt.ejecutar()
            self.assertEqual(len(solves), 1)
            self.assertEqual(len(registros), 6)
            self.assertEqual(len(c.planes), 1)
            p, r = solves[0]
            for k, registro in enumerate(registros):
                self.assertIsNone(registro.error)
                self.assertEqual((registro.i, registro.indice_logico), (10 + k, k))
                self.assertEqual(registro.timestamp, datos.velas()[10 + k].timestamp)
                self.assertEqual(registro.plan_despues.vista.k, k)
                self.assertEqual(registro.plan_despues.status_solver, pywraplp.Solver.OPTIMAL)
                self.assertIs(registro.plan_despues.problema, p)
                self.assertIs(registro.plan_despues.resultado, r)
                self.assertEqual(registro.observacion.evento, Event.START if k == 0 else Event.SUCCESS)
                for estado in (registro.antes, registro.despues):
                    self.assertAlmostEqual(estado.magnitudes.pl,
                                           float(pl_manual(estado.abiertas, registro.precio)), delta=1e-6)
                    self.assertAlmostEqual(estado.magnitudes.bn_acumulado,
                                           float(bn_manual(estado)), delta=1e-6)
                    self.assertAlmostEqual(estado.magnitudes.eq,
                                           estado.magnitudes.bn_acumulado + estado.magnitudes.pl, delta=1e-6)
                esperado_pl, esperado_bn, esperado_eq = (r.pl0, r.bn0, r.eq0) if k == 0 else (
                    r.pl(k, 'a'), r.bn(k, 'a'), r.eq(k, 'a'))
                self.assertAlmostEqual(registro.despues.magnitudes.pl, esperado_pl, delta=1e-6)
                self.assertAlmostEqual(float(registro.despues.bn_acumulado - registro.antes.bn_acumulado),
                                       esperado_bn, delta=1e-6)
                self.assertAlmostEqual(registro.despues.magnitudes.eq, esperado_eq, delta=1e-6)
                if k:
                    self.assertEqual(registro.antes.abiertas, registros[k - 1].despues.abiertas)
                    self.assertEqual(registro.antes.bn_acumulado, registros[k - 1].despues.bn_acumulado)
            with TemporaryDirectory() as carpeta:
                forex_path, equity_path = Path(carpeta) / 'plan.png', Path(carpeta) / 'equity.png'
                forex = dibujar_plan(c.planes[0], guardar_en=str(forex_path))
                equity = dibujar_evolucion(registros, guardar_en=str(equity_path))
                try:
                    self.assertGreater(forex_path.stat().st_size, 0)
                    self.assertGreater(equity_path.stat().st_size, 0)
                    self.assertEqual(list(equity.axes[0].lines[0].get_ydata()),
                                     [e.despues.magnitudes.eq for e in registros])
                    self.assertEqual(list(equity.axes[0].lines[0].get_xdata()), list(range(6)))
                    self.assertEqual(len(solves), 1)
                finally:
                    plt.close(forex)
                    plt.close(equity)
        with self.assertRaises(RuntimeError):
            bt.ejecutar()

    def test_a_t07_prefijo_causal_futuros_distintos_y_margen_original(self):
        primeros = []
        for movimientos in ((1, 1), (0, 0)):
            c = controlador([inicio(), replan(True), replan(True)], clasificar=False)
            datos = serie(movimientos, movimientos[-1])
            velas = datos.velas()
            with proveedor([resultado()] * 3) as solves:
                registros = BackTestTracking(datos, c).ejecutar()
            self.assertEqual(len(registros), 3)
            self.assertEqual(len(solves), 3)
            self.assertEqual([r.i for r in registros], [10, 11, 12])
            for r in registros:
                self.assertEqual([v.timestamp for v in r.historial],
                                 [v.timestamp for v in velas[r.i - 10:r.i]])
                self.assertTrue(all(v.timestamp < r.timestamp for v in r.historial))
                self.assertEqual(r.precio.bid, velas[r.i - 1].close.bid)
            primeros.append(registros[0])
        self.assertEqual(primeros[0].historial, primeros[1].historial)
        self.assertEqual(primeros[0].plan_despues.vista.aciertos, primeros[1].plan_despues.vista.aciertos)
        self.assertEqual(primeros[0].plan_despues.vista.fallos, primeros[1].plan_despues.vista.fallos)
        self.assertEqual(primeros[0].plan_despues.problema.trayectoria_fallo,
                         primeros[1].plan_despues.problema.trayectoria_fallo)
        self.assertEqual(primeros[0].operaciones, primeros[1].operaciones)

    def test_a_t08_dos_instancias_reales_n1_independientes(self):
        controladores = [controlador([inicio()], n=1) for _ in range(2)]
        for c in controladores:
            registro = ejecutar(c)
            self.assertEqual(registro.antes.abiertas, ())
            self.assertEqual(registro.antes.bn_acumulado, 0)
            self.assertEqual(registro.plan_despues.status_solver, pywraplp.Solver.OPTIMAL)
        a, b = controladores
        self.assertIsNot(a.market, b.market)
        self.assertNotEqual(a.ejecucion_id, b.ejecucion_id)
        self.assertIsNot(a.planes[0].resultado, b.planes[0].resultado)

    def test_a_t06_backtest_detiene_instantes_posteriores_sin_liquidacion(self):
        c = controlador([inicio(), replan(True)], clasificar=False)
        with proveedor([None], status=pywraplp.Solver.INFEASIBLE) as solves:
            bt = BackTestTracking(serie([1, 1]), c)
            with self.assertRaises(TrackingExecutionError):
                bt.ejecutar()
        self.assertEqual(len(solves), 1)
        self.assertEqual(len(bt.registros), 1)
        self.assertEqual(bt.registros[0].plan_despues.status_solver, pywraplp.Solver.INFEASIBLE)
        self.assertIsNone(bt.registros[0].plan_despues.resultado)
        self.assertEqual(bt.registros[0].operaciones, ())

    def test_a_t06_infactibilidad_real_preserva_inputs_y_no_opera(self):
        from mcpa.controlador_tracking import ControladorMPCTracking
        from predict_ia import PredictorFijo
        from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
        from tracking_fixtures import ScriptPolicy
        class GeneradorInfactible:
            def calcular(self, eq, i, n, **kwargs):
                return [10000.] * n
        c = ControladorMPCTracking(
            PredictorFijo(['SUBE'], R, SPREAD), None, GeneradorInfactible(), 1,
            SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
            ScriptPolicy([inicio()]))
        with self.assertRaises(TrackingExecutionError) as err:
            ejecutar(c)
        r = err.exception.record
        self.assertEqual(r.plan_despues.status_solver, pywraplp.Solver.INFEASIBLE)
        self.assertEqual(r.plan_despues.trayectoria_fallo, (10000.,))
        self.assertEqual(r.plan_despues.problema.trayectoria_fallo, (10000.,))
        self.assertIsNone(r.plan_despues.resultado)
        self.assertEqual(r.operaciones, ())
        self.assertEqual(c.market.positions_open, [])

    def test_a_t07_fin_historico_no_liquida_posiciones_abiertas(self):
        from tracking_fixtures import posicion
        c = controlador([inicio()])
        with proveedor([resultado([posicion()], pl=-.12, eq=-.12)]):
            registros = BackTestTracking(serie([]), c).ejecutar()
        self.assertEqual(len(registros), 1)
        self.assertEqual(c.market.positions_open[0].lots_open, D('.01'))
        self.assertEqual(c.market.positions_closed, [])
        self.assertEqual([o.accion for o in registros[0].operaciones], ['abrir'])


if __name__ == '__main__':
    unittest.main()
