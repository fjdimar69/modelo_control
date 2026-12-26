from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D
import unittest
from unittest.mock import patch

from lp_model.resultado import MagnitudesEscenario
from tracking.captura import ExecutionEvidence
from tracking.contracts import Action, TrackingDecision, TrackingExecutionError
from tracking.ejecutor import EjecutorPlan
from tracking_fixtures import (P0, T0, SPREAD, cierre, controlador, ejecutar, inicio,
                               nodo, posicion, precio, proveedor, replan, resultado)


def plan_dos_nodos():
    # BUY .02 en raíz; cierra .01 en k1 y .01 en k2; SELL .01 en k1, cierra en k2.
    return resultado([
        posicion(lots=.02, cierres=(cierre(1, P0 + D('.001'), .01),
                                   cierre(2, P0 + D('.002'), .01),
                                   cierre(1, P0 - D('.001'), .02, 'f'))),
        posicion('venta', k=1, lots=.01, bid=P0 + D('.001'),
                 cierres=(cierre(2, P0 + D('.002') + SPREAD, .01),)),
    ], pl=-.24, eq=-.24, magnitudes={
        (1, 'a'): MagnitudesEscenario(.76, .88, 1.64),
        (2, 'a'): MagnitudesEscenario(0, .76, 1.64),
    })


class TestEjecucionTracking(unittest.TestCase):
    def test_a_t04_nodos_compra_venta_parcial_total_y_posiciones_nuevas(self):
        c = controlador([inicio(), nodo(1), nodo(2)])
        with proveedor([plan_dos_nodos()]) as solves:
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
            d = ejecutar(c, 12, P0 + D('.002'))
        self.assertEqual(len(solves), 1)
        self.assertEqual([(v.ticket, v.lots_open) for v in b.despues.abiertas],
                         [(1, D('.01')), (2, D('.01'))])
        self.assertEqual(b.despues.bn_acumulado, D('.88'))
        self.assertAlmostEqual(b.despues.magnitudes.pl, .76, delta=1e-6)
        self.assertEqual(d.despues.abiertas, ())
        self.assertEqual(d.despues.bn_acumulado, D('1.64'))
        self.assertEqual([o.ticket for o in d.operaciones], [1, 2])
        self.assertEqual(d.plan_despues.vista.nodos_ejecutados, (0, 1, 2))
        self.assertTrue(all(not v.activa for v in d.plan_despues.vista.vinculos))
        self.assertEqual(a.despues.abiertas[0].lots_open, D('.02'))
        self.assertEqual(a.despues.abiertas[0].closes, ())
        self.assertEqual(a.plan_despues.vista.vinculos[0].ticket, 1)
        with self.assertRaises(FrozenInstanceError):
            a.despues.abiertas[0].lots_open = D('.99')

    def test_a_t04_varias_previas_mapeadas_tras_mutar_lista_abierta(self):
        c = controlador([inicio(), nodo(1)])
        c.market.open_buy(precio(), D('.02'), T0)
        c.market.open_sell(precio(P0 + D('.001')), D('.03'), T0)
        c.market.open_buy(precio(P0 - D('.001')), D('.04'), T0)
        r = resultado([
            posicion(k=-1, lots=.02, cierres=(cierre(0, P0, .02),)),
            posicion('venta', k=-1, lots=.03, bid=P0 + D('.001'),
                     cierres=(cierre(1, P0 + D('.001') + SPREAD, .01),)),
            posicion(k=-1, lots=.04, bid=P0 - D('.001'),
                     cierres=(cierre(1, P0 + D('.001'), .04),)),
            posicion('venta', lots=.01, cierres=(cierre(1, P0 + D('.001') + SPREAD, .01),)),
        ], pl=6.04, bn=-.24, eq=5.80, magnitudes={
            (1, 'a'): MagnitudesEscenario(-.24, 6.28, 5.80),
        })
        # k1: SELL previa cierra -.12, BUY previa +7.52, SELL raíz -1.12 => +6.28.
        with proveedor([r]):
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual([p.ticket for p in a.despues.abiertas], [2, 3, 4])
        self.assertEqual([o.ticket for o in b.operaciones], [2, 3, 4])
        self.assertEqual([(p.ticket, p.lots_open) for p in b.despues.abiertas], [(2, D('.02'))])
        self.assertEqual(b.despues.bn_acumulado, D('6.04'))

    def test_a_t04_cierres_totales_no_reutilizables_y_nodo_duplicado(self):
        c = controlador([inicio(), nodo(1), nodo(2)])
        corrupto = resultado([
            posicion(cierres=(cierre(1, P0 + D('.001'), .01),
                              cierre(2, P0 + D('.002'), .01))),
        ], pl=-.12, eq=-.12, magnitudes={(1, 'a'): MagnitudesEscenario(0, .88, .88)})
        with proveedor([corrupto]):
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 12, P0 + D('.002'))
        self.assertIn('cerrado', err.exception.record.error)
        self.assertEqual(err.exception.record.operaciones, ())
        e = EjecutorPlan()
        with self.assertRaisesRegex(ValueError, 'repetido'):
            e.ejecutar_nodo(b.plan_despues, 1, precio(P0 + D('.001')), T0,
                           c.market, ExecutionEvidence())
        with self.assertRaises(ValueError):
            e.preparar_nodo(replace(a.plan_despues, vista=replace(
                a.plan_despues.vista, estado='abandonado')), 1,
                precio(P0 + D('.001')), c.market)

    def test_a_t04_snapshot_antiguo_no_permite_repetir_nodo_sin_operaciones(self):
        c = controlador([inicio(), nodo(1)])
        with proveedor([resultado()]):
            a = ejecutar(c)
            ejecutar(c, 11, P0 + D('.001'))
        with self.assertRaises(ValueError):
            c._ejecutor.ejecutar_nodo(a.plan_despues, 1, precio(P0 + D('.001')),
                                     T0, c.market, ExecutionEvidence())

    def test_a_t04_snapshot_activo_historico_no_revive_plan_abandonado(self):
        c = controlador([inicio(), replan()])
        with proveedor([resultado(), resultado()]):
            a = ejecutar(c)
            ejecutar(c, 11, P0 + D('.001'))
        with self.assertRaises(ValueError):
            c._ejecutor.ejecutar_nodo(a.plan_despues, 1, precio(P0 + D('.001')),
                                     T0, c.market, ExecutionEvidence())

    def test_a_t04_cantidades_invalidas_rechazadas_antes_de_operar(self):
        for lots in (-.01, float('nan'), .015, .11):
            c = controlador([inicio()])
            with self.subTest(lots=lots), proveedor([resultado([posicion(lots=lots)])]):
                with self.assertRaises(TrackingExecutionError):
                    ejecutar(c)
                self.assertEqual(c.market.positions_open, [])
                self.assertEqual(c.registros[0].operaciones, ())

    def test_a_t05_replanificar_mismo_i_no_ejecuta_nodo_viejo(self):
        c = controlador([inicio(), replan()])
        def segundo(problema, bn):
            self.assertEqual(bn, 0)
            self.assertEqual(problema.posiciones_pasadas[0].lots_max, .02)
            return resultado([posicion(k=-1, lots=.02)], pl=1.76, eq=1.76)
        with proveedor([plan_dos_nodos(), segundo]) as solves:
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual(len(solves), 2)
        self.assertEqual(b.operaciones, ())
        self.assertEqual(b.plan_despues.vista.nodos_ejecutados, (0,))
        self.assertEqual(b.ciclo_despues.eq_referencia, a.ciclo_despues.eq_referencia)
        self.assertEqual(b.despues.abiertas[0].lots_open, D('.02'))
        self.assertEqual(b.plan_antes.vista.k, 0)

    def test_a_t05_fallo_observado_replanifica_sin_ejecutar_la_rama_f(self):
        c = controlador([inicio(), replan()])
        with proveedor([plan_dos_nodos(), resultado([posicion(k=-1, lots=.02)],
                                                  pl=-2.24, eq=-2.24)]) as solves:
            ejecutar(c)
            b = ejecutar(c, 11, P0 - D('.001'))
        from tracking.contracts import Event
        self.assertEqual(b.observacion.evento, Event.FAILURE)
        self.assertEqual(len(solves), 2)
        self.assertEqual(b.operaciones, ())
        self.assertEqual(b.despues.abiertas[0].lots_open, D('.02'))
        self.assertEqual(b.plan_despues.vista.k, 0)

    def test_a_t05_liquidacion_referencia_y_raiz_ordenadas_sin_reset_market(self):
        decision = TrackingDecision(Action.CLOSE_AND_RESTART, 'liquidación de prueba',
                                    nuevo_ciclo=True, umbral=D('.50'))
        c = controlador([inicio(), decision])
        market_original = c.market
        def segundo(problema, bn):
            self.assertEqual(bn, 1.76)
            self.assertEqual(problema.posiciones_pasadas, ())
            return resultado([posicion('venta', bid=P0 + D('.001'))], pl=-.12, eq=1.64)
        with proveedor([plan_dos_nodos(), segundo]) as solves:
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual(len(solves), 2)
        self.assertIs(c.market, market_original)
        self.assertEqual([(o.accion, o.ticket) for o in b.operaciones], [('cerrar', 1), ('abrir', 2)])
        self.assertEqual(b.ciclo_despues.eq_referencia, D('1.76'))
        self.assertEqual(b.comprobacion_umbral.referencia, D(0))
        self.assertEqual(b.comprobacion_umbral.objetivo_absoluto, D('.50'))
        self.assertEqual(b.comprobacion_umbral.delta_observado, D('1.76'))
        fases = [f.fase for f in b.fases]
        self.assertLess(fases.index('liquidado'), fases.index('referencia_ciclo'))
        self.assertLess(fases.index('referencia_ciclo'), fases.index('prediccion'))
        referencia = next(f for f in b.fases if f.fase == 'referencia_ciclo')
        self.assertIsNone(referencia.plan_id)
        self.assertEqual(referencia.ciclo_id, b.ciclo_despues.id)
        liquidado = next(f for f in b.fases if f.fase == 'liquidado')
        self.assertEqual(liquidado.mercado.abiertas, ())
        self.assertEqual(liquidado.mercado.magnitudes.pl, 0)
        self.assertEqual(len(c.market.positions_closed), 1)
        self.assertNotEqual(a.ciclo_despues.id, b.ciclo_despues.id)

    def test_a_t06_infactible_ausencia_y_excepcion_detienen_sin_reusar(self):
        for status, respuesta in ((2, None), (0, None), (4, RuntimeError('backend roto'))):
            c = controlador([inicio(), replan()])
            with proveedor([plan_dos_nodos(), respuesta], status=status) as solves:
                # El primer intento necesita status utilizable para llegar al segundo.
                if status in (2, 4):
                    with self.assertRaises(TrackingExecutionError):
                        ejecutar(c)
                    self.assertEqual(c.registros[0].operaciones, ())
                else:
                    ejecutar(c)
                    with self.assertRaises(TrackingExecutionError):
                        ejecutar(c, 11, P0 + D('.001'))
                    self.assertEqual(c.market.positions_open[0].lots_open, D('.02'))
            self.assertTrue(c.detenido)
            self.assertIsNotNone(c.registros[-1].plan_despues.problema)
            with self.assertRaisesRegex(RuntimeError, 'detenido'):
                ejecutar(c, 12)

    def test_a_t06_ejecucion_parcial_registra_hechos_y_no_promete_rollback(self):
        c = controlador([inicio()])
        r = resultado([posicion(), posicion('venta')], pl=-.24, eq=-.24)
        with proveedor([r]), patch.object(c.market, 'open_sell', side_effect=RuntimeError('interrumpido')):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c)
        registro = err.exception.record
        self.assertEqual(len(registro.propuestas), 2)
        self.assertEqual(len(registro.operaciones), 1)
        self.assertEqual(registro.despues.abiertas[0].ticket, 1)
        self.assertEqual(registro.despues.magnitudes.pl, -.12)
        self.assertEqual(registro.plan_despues.vista.estado, 'error')
        self.assertEqual(registro.plan_despues.vista.vinculos[0].ticket, 1)

    def test_a_t06_reconciliacion_y_desajuste_de_volumen_fatales(self):
        c = controlador([inicio()])
        with proveedor([resultado([posicion()], pl=0, eq=0)]):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c)
        self.assertIn('Reconciliación PL', err.exception.record.error)
        self.assertEqual(c.market.positions_open[0].lots_open, D('.01'))
        c = controlador([inicio(), nodo(1)])
        with proveedor([plan_dos_nodos()]):
            ejecutar(c)
            c.market.close_position(1, precio(), T0, D('.01'))
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0 + D('.001'))
        self.assertIn('volumen/ticket', err.exception.record.error)
        self.assertEqual(err.exception.record.operaciones, ())

    def test_a_t06_rama_no_observada_y_error_explicito_no_operan(self):
        for decision in (nodo(1), TrackingDecision(Action.ERROR, 'rechazo explícito')):
            c = controlador([inicio(), decision])
            with proveedor([plan_dos_nodos()]):
                ejecutar(c)
                with self.assertRaises(TrackingExecutionError):
                    ejecutar(c, 11, P0 - D('.001'))
            self.assertEqual(c.registros[-1].operaciones, ())
            self.assertEqual(c.market.positions_open[0].lots_open, D('.02'))

    def test_a_t07_bn_inicial_y_referencia_ciclo_distinta_del_eq_contemporaneo(self):
        c = controlador([inicio(), replan()])
        b = c.market.open_buy(precio(), D('.02'), T0)
        c.market.close_position(b.ticket, precio(P0 + D('.001')), T0, D('.01'))
        respuestas = [resultado([posicion(k=-1)], pl=-.12, eq=.76),
                      resultado([posicion(k=-1)], pl=.88, eq=1.76)]
        with proveedor(respuestas) as solves:
            a = ejecutar(c)
            b = ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual([bn for _, bn in solves], [.88, .88])
        self.assertEqual(a.ciclo_despues.eq_referencia, D('.76'))
        self.assertEqual(b.ciclo_despues.eq_referencia, D('.76'))
        self.assertEqual(b.antes.magnitudes.eq, 1.76)
        self.assertEqual(b.plan_despues.problema.trayectoria_fallo, (.64, 1.52, 1.76, 1.76, 1.76))
        self.assertIsNone(b.plan_despues.problema.trayectoria_acierto)

    def test_a_t08_none_cero_y_trayectorias_no_se_regeneran_al_continuar(self):
        c = controlador([inicio(), nodo(1)])
        predictor = c._planificador.predictor
        generador = c._planificador.generadores[1]
        with proveedor([resultado()]) as solves, \
             patch.object(predictor, 'predecir', wraps=predictor.predecir) as predice, \
             patch.object(generador, 'calcular', return_value=[0.] * 5) as genera:
            a = ejecutar(c)
            ejecutar(c, 11, P0 + D('.001'))
        self.assertEqual(len(solves), 1)
        self.assertEqual(predice.call_count, 1)
        self.assertEqual(genera.call_count, 1)
        self.assertIsNone(a.plan_despues.problema.trayectoria_acierto)
        self.assertEqual(a.plan_despues.problema.trayectoria_fallo, (0.,) * 5)

    def test_a_t06_fallo_de_valoracion_posterior_queda_registrado(self):
        c = controlador([inicio()])
        original = c.market.magnitudes
        def valorar(p):
            if c.market.positions_open:
                raise RuntimeError('valoración interrumpida')
            return original(p)
        with proveedor([resultado([posicion()], pl=-.12, eq=-.12)]), \
             patch.object(c.market, 'magnitudes', side_effect=valorar):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c)
        r = err.exception.record
        self.assertEqual(len(r.operaciones), 1)
        self.assertEqual(len(r.despues.abiertas), 1)
        self.assertIsNone(r.despues.magnitudes)
        self.assertIn('valoración interrumpida', r.error)

    def test_a_t06_factible_no_optimo_se_distingue_y_tickets_invalidos_se_rechazan(self):
        c = controlador([inicio()])
        with proveedor([resultado()], status=1):
            r = ejecutar(c)
        self.assertEqual(r.plan_despues.status_solver, 1)
        c = controlador([inicio()])
        c.market.open_buy(precio(), D('.01'), T0)
        with proveedor([resultado([posicion('venta', k=-1)])]):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c)
        self.assertIn('Correspondencia LP/ticket', err.exception.record.error)
        self.assertEqual(err.exception.record.operaciones, ())

    def test_a_t06_solucion_incompleta_o_con_nodos_invalidos_no_se_aplica(self):
        invalidas = [
            resultado([replace(posicion(), escenario_apertura='f')]),
            replace(resultado(), magnitudes={}),
            resultado([posicion(k=1, bid=P0 + D('.005'))]),
            resultado([posicion(cierres=(cierre(0, P0, .01),))]),
        ]
        for r in invalidas:
            c = controlador([inicio()])
            with self.subTest(r=r), proveedor([r]):
                with self.assertRaises(TrackingExecutionError) as err:
                    ejecutar(c)
            self.assertEqual(err.exception.record.operaciones, ())
            self.assertEqual(c.market.positions_open, [])


if __name__ == '__main__':
    unittest.main()
