from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal as D
import unittest

from common import Candle
from tracking.contracts import Event, PlanView, PriceSnapshot, TrackingExecutionError
from tracking.precios import observar
from tracking_fixtures import (P0, T0, controlador, ejecutar, inicio, nodo, precio,
                               proveedor, replan, resultado)


class TestContratosTracking(unittest.TestCase):
    def test_a_t01_strategy_nuevo_continuar_replanificar(self):
        policy_controller = controlador([inicio(), nodo(1), replan()])
        with proveedor([resultado(), resultado()]) as solves:
            a = ejecutar(policy_controller)
            b = ejecutar(policy_controller, 11, P0 + D('.001'))
            c = ejecutar(policy_controller, 12, P0 + D('.002'))
        self.assertEqual(len(solves), 2)
        self.assertEqual([r.plan_despues.vista.k for r in (a, b, c)], [0, 1, 0])
        self.assertEqual(a.ciclo_despues.id, c.ciclo_despues.id)
        self.assertNotEqual(a.plan_despues.vista.id, c.plan_despues.vista.id)
        self.assertEqual(policy_controller.planes[0].vista.estado, 'abandonado')

    def test_a_t02_indices_ids_snapshots_y_ciclos_independientes(self):
        c = controlador([inicio(), replan(True)])
        with proveedor([resultado(), resultado()]):
            a, b = ejecutar(c), ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual((a.i, a.indice_logico, a.plan_despues.vista.origen_i), (10, 0, 10))
        self.assertEqual((b.i, b.indice_logico, b.plan_despues.vista.origen_logico), (11, 1, 1))
        self.assertNotEqual(a.ciclo_despues.id, b.ciclo_despues.id)
        self.assertEqual(c.ciclos[0].estado, 'terminado')
        with self.assertRaises(FrozenInstanceError):
            a.plan_despues.vista.k = 4
        with self.assertRaises(FrozenInstanceError):
            a.precio.bid = D('2')
        self.assertEqual(a.plan_despues.vista.estado, 'activo')
        self.assertEqual(a.plan_despues.vista.nodos_ejecutados, (0,))
        otro = controlador([inicio()])
        self.assertNotEqual(c.ejecucion_id, otro.ejecucion_id)

    def test_a_t03_clasificacion_exacta_y_ambiguedad(self):
        a = PriceSnapshot.of(precio(P0 + D('.001')))
        f = PriceSnapshot.of(precio(P0 - D('.001')))
        plan = PlanView('p', 'c', 10, 0, T0, 1, (a,), (f,), k=0, estado='activo')
        self.assertEqual(observar(plan, 11, a.to_price(), True).evento, Event.SUCCESS)
        self.assertEqual(observar(plan, 11, f.to_price(), True).evento, Event.FAILURE)
        for observado in (precio(P0), precio(P0 + D('.00100000001'))):
            with self.assertRaisesRegex(ValueError, 'fuera'):
                observar(plan, 11, observado, True)
        p = a.to_price()
        p = type(p)(p.bid, p.ask + D('.00001'))
        with self.assertRaisesRegex(ValueError, 'fuera'):
            observar(plan, 11, p, True)
        with self.assertRaisesRegex(ValueError, 'ambiguo'):
            observar(replace(plan, fallos=(a,)), 11, a.to_price(), True)
        with self.assertRaisesRegex(ValueError, 'incompletas'):
            observar(replace(plan, fallos=()), 11, a.to_price(), True)
        with self.assertRaisesRegex(ValueError, 'temporal'):
            observar(plan, 12, a.to_price(), True)
        self.assertEqual(observar(replace(plan, k=1), 12, a.to_price(), True).evento, Event.END)

    def test_a_t03_error_fuera_de_arbol_conserva_ambas_ramas(self):
        c = controlador([inicio(), replan()])
        with proveedor([resultado()]) as solves:
            ejecutar(c)
            with self.assertRaises(TrackingExecutionError) as error:
                ejecutar(c, 11, P0 + D('.0005'))
        r = error.exception.record
        self.assertEqual(len(solves), 1)
        self.assertEqual(r.observacion.evento, Event.ERROR)
        self.assertIsNotNone(r.observacion.acierto)
        self.assertIsNotNone(r.observacion.fallo)
        self.assertEqual(r.operaciones, ())
        self.assertTrue(c.detenido)

    def test_a_t03_clasificacion_no_gobierna_policy_sin_seguimiento(self):
        c = controlador([inicio(), replan(True)], clasificar=False)
        with proveedor([resultado(), resultado()]) as solves:
            ejecutar(c)
            r = ejecutar(c, 11, P0 + D('.0005'))
        self.assertEqual(len(solves), 2)
        self.assertEqual(r.observacion.evento, Event.UNCLASSIFIED)

    def test_a_t03_bid_ask_validos_con_spread_observado_variable(self):
        c = controlador([inicio(), replan(True)], clasificar=False)
        with proveedor([resultado(), resultado()]):
            ejecutar(c)
            p = precio(P0 + D('.0005'))
            p = type(p)(p.bid, p.ask + D('.00001'))
            r = c.ejecutar(11, p, T0 + timedelta(minutes=11), [])
        self.assertEqual(r.precio.ask, p.ask)
        self.assertEqual(r.plan_despues.problema.precio_inicial.ask, p.ask)

    def test_a_t03_reloj_precio_e_historico_inconsistentes(self):
        for i, ts in ((12, T0 + timedelta(minutes=12)), (11, T0)):
            c = controlador([inicio(), replan()])
            with proveedor([resultado()]):
                ejecutar(c)
                with self.assertRaises(TrackingExecutionError):
                    c.ejecutar(i, precio(P0 + D('.001')), ts, [])
            self.assertEqual(len(c.registros), 2)
        for p, ts in ((precio(P0 + D('.001')), T0), (precio(), T0 + timedelta(days=1))):
            c = controlador([inicio()])
            vela = Candle(ts, precio(), precio(), precio(), precio(), 1)
            with self.assertRaises(TrackingExecutionError):
                c.ejecutar(10, p, T0 + timedelta(minutes=10), [vela])
            self.assertEqual(c.registros[0].operaciones, ())

    def test_a_t06_precio_ausente_o_no_finito_tambien_genera_registro(self):
        from tracking.captura import estado_para_equity
        for p in (None, precio(D('NaN')), precio(D('-1'))):
            c = controlador([inicio()])
            with self.assertRaises(TrackingExecutionError) as err:
                c.ejecutar(10, p, T0, [])
            r = err.exception.record
            self.assertEqual(c.registros, (r,))
            self.assertEqual(r.operaciones, ())
            self.assertIsNone(r.despues.magnitudes)
            self.assertIsNone(estado_para_equity(r).eq_despues_operar)
            self.assertTrue(c.detenido)

    def test_a_t01_decisiones_ilegales_y_motivo_obligatorio(self):
        from tracking.contracts import Action, TrackingDecision
        for d in (replan(), nodo(1), TrackingDecision(Action.START_PLAN, ''),
                  TrackingDecision(Action.START_PLAN, 'sin indicar ciclo')):
            c = controlador([d])
            with self.assertRaises(TrackingExecutionError):
                ejecutar(c)
            self.assertEqual(c.planes, ())
            self.assertEqual(c.market.positions_open, [])

    def test_a_t01_otra_clase_policy_y_contexto_sin_objetos_vivos(self):
        from tracking.policy import TrackingPolicy
        class OtraPolicy(TrackingPolicy):
            requiere_clasificacion = False
            def decidir(self, contexto):
                self.contexto = contexto
                return inicio()
        # Se inyecta otra implementación por el mismo constructor público.
        from mcpa.controlador_tracking import ControladorMPCTracking
        from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
        from predict_ia import PredictorFijo
        from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
        from tracking_fixtures import R, SPREAD
        p = OtraPolicy()
        c = ControladorMPCTracking(PredictorFijo(['SUBE'] * 5, R, SPREAD), None,
                                  TrayectoriaFalloPropuesta(), 5, SPREAD,
                                  EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA), p)
        with proveedor([resultado()]):
            ejecutar(c)
        self.assertIsNone(p.contexto.plan)
        self.assertFalse(hasattr(p.contexto, 'solver'))
        self.assertFalse(hasattr(p.contexto.mercado, 'open_buy'))
        with self.assertRaises(FrozenInstanceError):
            p.contexto.mercado.bn_acumulado = D(3)

    def test_a_t02_fin_de_plan_y_nueva_raiz_sin_segunda_observacion(self):
        c = controlador([inicio(), nodo(1), replan(True)], n=1)
        with proveedor([resultado(n=1), resultado(n=1)]) as solves:
            ejecutar(c)
            ejecutar(c, 11, P0 + D('.001'))
            ultimo = ejecutar(c, 12, P0 + D('.002'))
        self.assertEqual(len(solves), 2)
        self.assertEqual(ultimo.observacion.evento, Event.END)
        self.assertEqual(ultimo.plan_despues.vista.k, 0)
        self.assertEqual(len(c.registros), 3)
        self.assertEqual(len(c._policy.contextos), 3)


if __name__ == '__main__':
    unittest.main()
