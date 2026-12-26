"""SPEC-012D: estados/DTO de contrato e integración real, sin forzar al solver."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D
import unittest
from unittest.mock import patch

from back_test.backtest_tracking import BackTestTracking
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from lp_model.resultado import MagnitudesEscenario
from market.market import MagnitudesMarket
from mcpa.controlador_tracking import ControladorMPCTracking
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from ortools.linear_solver import pywraplp
from predict_ia import PredictorFijo
from tracking.contracts import (Action, CandleSnapshot, CycleState, Event, MarketSnapshot,
                                Observation, PlanView, PriceSnapshot, TrackingContext,
                                TrackingExecutionError)
from tracking.profit_target_tracking import ProfitTargetTracking
from tracking_fixtures import (P0, R, SPREAD, T0, cierre, ejecutar, posicion,
                               precio, proveedor, resultado)
from test_success_path_tracking import contadores, mantener, plan_terminal, serie


TOL = 1e-6


def controlador(u=D('.88'), direccion='SUBE', n=5):
    return ControladorMPCTracking(
        PredictorFijo([direccion] * n, R, SPREAD), None, TrayectoriaFalloPropuesta(),
        n, SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
        ProfitTargetTracking(u))


def contexto(eq, ref='0', *, evento=Event.SUCCESS, k=1, n=5):
    """Payload plano de contrato con EQ/BN realizado; no es una salida de solver."""
    eq, ref = D(eq), D(ref)
    return TrackingContext(
        10 + k, k, T0, PriceSnapshot.of(precio()),
        MarketSnapshot(MagnitudesMarket(0, float(eq), float(eq)), eq, (), (), eq_real=eq),
        CycleState('C0', 10, 0, ref),
        PlanView('O0', 'C0', 10, 0, T0, n, k=k-1, estado='activo'),
        Observation(evento, k))


def abrir_buy(problema, bn):
    return resultado([posicion(bid=problema.precio_inicial.bid)], pl=-.12, eq=bn-.12,
                     n=problema.n)


def plan_con_orden_en_acierto():
    # Previo a P1a EQ=.88; abrir el SELL previsto lo reduciría a .76.
    return resultado([posicion(), posicion('venta', k=1, bid=P0+R)], pl=-.12, eq=-.12,
                     magnitudes={(1, 'a'): MagnitudesEscenario(.76, 0, .76)})


def plan_varios():
    # k1: cierre parcial BUY y apertura SELL. k2: el plan propone otro BUY,
    # pero el umbral debe liquidar antes de ejecutar esa apertura.
    return resultado([
        posicion(lots=.04, cierres=(cierre(1, P0+R, .01),)),
        posicion('venta', k=1, lots=.01, bid=P0+R),
        posicion(k=2, lots=.01, bid=P0+2*R),
    ], pl=-.48, eq=-.48, magnitudes={
        (1, 'a'): MagnitudesEscenario(2.52, .88, 3.40),
        (2, 'a'): MagnitudesEscenario(4.40, 0, 5.28),
    })


class TestPolicyProfitTarget(unittest.TestCase):
    def test_p_t01_umbral_tipo_unidad_y_configuracion_inmutables(self):
        with self.assertRaises(TypeError):
            ProfitTargetTracking()
        for u in (None, True, 1, .88, '.88', D(0), D('-1'), D('NaN'), D('sNaN'),
                  D('Infinity'), D('-Infinity')):
            with self.subTest(u=repr(u)), self.assertRaises((TypeError, ValueError)):
                ProfitTargetTracking(u)
        for unidad in ('USD', 'EUR', 'pips', None):
            with self.subTest(unidad=unidad), self.assertRaises(ValueError):
                ProfitTargetTracking(D('.88'), unidad=unidad)
        p = ProfitTargetTracking(D('.88'), unidad='puntos_lote')
        self.assertTrue(p.requiere_clasificacion)
        with self.assertRaises(FrozenInstanceError):
            p.U = D('4')

    def test_p_t03_frontera_decimal_no_redondear_desde_float(self):
        p = ProfitTargetTracking(D('.88'))
        inferior = D('.8799999999999999999999999999')
        self.assertEqual(float(inferior), .88)  # La conversión perdería la frontera.
        for eq, accion in ((inferior, Action.EXECUTE_NODE), (D('.88'), Action.CLOSE_AND_RESTART),
                           (D('.8800000000000000000000000001'), Action.CLOSE_AND_RESTART)):
            with self.subTest(eq=eq):
                decision = p.decidir(contexto(eq))
                self.assertEqual(decision.accion, accion)
                self.assertEqual(decision.umbral, D('.88'))

    def test_p_t04_incremento_relativo_con_referencia_positiva_o_negativa(self):
        p = ProfitTargetTracking(D('4'))
        for ref in (D('-10'), D('10')):
            for delta, accion in ((D('3.9'), Action.EXECUTE_NODE),
                                   (D('4'), Action.CLOSE_AND_RESTART)):
                with self.subTest(ref=ref, delta=delta):
                    self.assertEqual(p.decidir(contexto(ref+delta, ref)).accion, accion)

    def test_p_t06_t08_ultimo_acierto_y_fallo_tienen_prioridad_distinta(self):
        p = ProfitTargetTracking(D('4'))
        for evento in (Event.SUCCESS, Event.FAILURE):
            for delta in (D('3.9'), D('4'), D('4.1')):
                with self.subTest(evento=evento, delta=delta):
                    d = p.decidir(contexto(delta, evento=evento, k=5))
                    alcanzado = evento == Event.SUCCESS and delta >= 4
                    self.assertEqual(d.accion, Action.CLOSE_AND_RESTART if alcanzado else Action.REOPTIMIZE)
                    self.assertEqual(d.nuevo_ciclo, alcanzado)
                    self.assertEqual(d.umbral, D('4') if evento == Event.SUCCESS else None)

    def test_p_t10_ejemplo_de_referencia_y_ausencia_de_eq_exacto(self):
        p = ProfitTargetTracking(D('4'))
        pasos = [contexto('-1.12', evento=Event.FAILURE), contexto('3.90', k=1), contexto('4', k=2)]
        self.assertEqual([p.decidir(c).accion for c in pasos],
                         [Action.REOPTIMIZE, Action.EXECUTE_NODE, Action.CLOSE_AND_RESTART])
        c = contexto('4')
        sin_exacto = replace(c, mercado=replace(c.mercado, eq_real=None))
        self.assertEqual(p.decidir(sin_exacto).accion, Action.ERROR)
        self.assertEqual(p.decidir(replace(c, observacion=Observation(Event.ERROR))).accion, Action.ERROR)


class TestContratosProfitTarget(unittest.TestCase):
    def test_p_t02_referencia_antes_de_k0_y_spread(self):
        c = controlador()
        with proveedor([abrir_buy]):
            r = ejecutar(c)
        self.assertEqual(r.antes.eq_real, D(0))
        self.assertEqual(r.ciclo_despues.eq_referencia, D(0))
        self.assertEqual(r.despues.eq_real, D('-.12'))
        self.assertIsNone(r.comprobacion_umbral)
        self.assertIsNone(r.decision.umbral)
        self.assertEqual(dict(r.configuracion)['policy'][1],
                         (('U', D('.88')), ('unidad', 'puntos_lote')))

    def test_p_t02_posiciones_iniciales_requieren_decision_del_propietario(self):
        c = controlador()
        pos = c.market.open_buy(precio(), D('.01'), T0)
        with proveedor([]) as solves:
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c)
        self.assertEqual(solves, [])
        self.assertEqual(err.exception.record.operaciones, ())
        self.assertIn('aprobación', err.exception.record.error)
        self.assertEqual(c.market.positions_open[0].ticket, pos.ticket)

    def test_p_t04_bn_previo_positivo_y_negativo_no_se_reinicia(self):
        for bid, bn in ((P0+R, D('.88')), (P0-R, D('-1.12'))):
            with self.subTest(bn=bn):
                c = controlador()
                pos = c.market.open_buy(precio(), D('.01'), T0)
                c.market.close_position(pos.ticket, precio(bid), T0, D('.01'))
                with proveedor([abrir_buy, mantener]):
                    a = ejecutar(c)
                    b = ejecutar(c, 11, P0+R)
                self.assertEqual(a.ciclo_despues.eq_referencia, bn)
                self.assertEqual(b.comprobacion_umbral.objetivo_absoluto, bn+D('.88'))
                self.assertEqual(b.comprobacion_umbral.delta_observado, D('.88'))
                self.assertEqual(b.ciclo_despues.eq_referencia, bn+D('.88'))
                self.assertEqual(b.despues.bn_acumulado, bn+D('.88'))
                self.assertEqual(len(c.market.positions_closed), 2)

    def test_p_t05_eq_real_previo_reemplaza_operaciones_previstas(self):
        c = controlador()
        with proveedor([plan_con_orden_en_acierto(), mantener]):
            ejecutar(c)
            r = ejecutar(c, 11, P0+R)
        self.assertEqual(r.antes.eq_real, D('.88'))
        self.assertAlmostEqual(r.plan_antes.resultado.eq(1, 'a'), .76, delta=TOL)
        self.assertEqual(r.decision.accion, Action.CLOSE_AND_RESTART)
        self.assertEqual([(o.accion, o.ticket) for o in r.operaciones], [('cerrar', 1)])
        self.assertEqual(r.ciclo_despues.eq_referencia, D('.88'))

    def test_p_t06_fallo_incluso_por_encima_de_u_no_recoge_beneficio(self):
        for direccion, bid in (('SUBE', P0-R), ('BAJA', P0+R)):
            with self.subTest(direccion=direccion):
                c = controlador(direccion=direccion)
                with proveedor([abrir_buy, mantener]):
                    a = ejecutar(c)
                    b = ejecutar(c, 11, bid)
                self.assertEqual(b.observacion.evento, Event.FAILURE)
                self.assertEqual(b.decision.accion, Action.REOPTIMIZE)
                self.assertFalse(b.decision.nuevo_ciclo)
                self.assertIsNone(b.comprobacion_umbral)
                self.assertIsNone(b.decision.umbral)
                self.assertEqual(b.operaciones, ())
                self.assertEqual(b.ciclo_despues, a.ciclo_despues)
                self.assertEqual(b.despues.abiertas, a.despues.abiertas)

    def test_p_t07_t08_t09_terminales_preservan_o_reinician_ciclo(self):
        for n, u, fallo in ((5, D('10'), False), (5, D('4'), False), (5, D('4'), True),
                            (1, D('4'), False), (1, D('.88'), False), (1, D('.88'), True)):
            with self.subTest(n=n, u=u, fallo=fallo):
                c = controlador(u, n=n)
                bids = [P0+k*R for k in range(n)] + [P0+(n-2 if fallo else n)*R]
                with proveedor([plan_terminal(n), mantener]) as solves:
                    registros = [ejecutar(c, 10+k, bid) for k, bid in enumerate(bids)]
                a, r = registros[0], registros[-1]
                alcanzado = not fallo and D(n)-D('.12') >= u
                self.assertEqual(len(solves), 2)
                self.assertEqual(c.planes[0].vista.nodos_ejecutados, tuple(range(n)))
                self.assertEqual(r.plan_despues.vista.nodos_ejecutados, (0,))
                self.assertEqual(r.decision.accion, Action.CLOSE_AND_RESTART if alcanzado else Action.REOPTIMIZE)
                self.assertEqual(len(c.ciclos), 2 if alcanzado else 1)
                self.assertEqual(len(r.operaciones), 1 if alcanzado else 0)
                self.assertEqual(r.ciclo_despues.eq_referencia,
                                 r.antes.eq_real if alcanzado else a.ciclo_despues.eq_referencia)
                self.assertEqual(r.plan_despues.vista.origen_i, 10+n)
                if fallo:
                    self.assertIsNone(r.comprobacion_umbral)
                else:
                    self.assertEqual(r.comprobacion_umbral.U, u)

    def test_p_t10_varios_fallos_y_horizontes_misma_referencia(self):
        c = controlador(D('4'), n=2)
        with proveedor([resultado(n=2)]*5) as solves:
            registros = BackTestTracking(serie([1, 1, 0, 1, 1, 0], n=2), c).ejecutar()
        self.assertEqual(len(solves), 5)
        self.assertEqual(len(c.ciclos), 1)
        self.assertEqual([r.indice_logico for r in registros if r.decision.accion != Action.EXECUTE_NODE],
                         [0, 2, 3, 5, 6])
        self.assertTrue(all(r.ciclo_despues.eq_referencia == 0 for r in registros))
        self.assertTrue(all(r.ciclo_despues.id == c.ciclos[0].id for r in registros))

    def test_p_t11_t12_varias_posiciones_cierres_previos_y_nueva_apertura(self):
        c = controlador(D('4'))
        mercado = c.market
        def nueva_raiz(problema, bn):
            self.assertEqual(problema.posiciones_pasadas, ())
            self.assertAlmostEqual(bn, 5.40, delta=TOL)
            return resultado([posicion('venta', bid=P0+2*R)], pl=-.12, eq=5.28)
        with proveedor([plan_varios(), nueva_raiz]) as solves:
            registros = BackTestTracking(serie([1, 1]), c).ejecutar()
        r = registros[-1]
        self.assertIs(c.market, mercado)
        self.assertEqual(len(solves), 2)
        self.assertEqual(r.antes.bn_acumulado, D('.88'))
        self.assertEqual(r.antes.eq_real, D('5.40'))
        self.assertEqual([(o.accion, o.ticket, o.lotes) for o in r.operaciones],
                         [('cerrar', 1, D('.03')), ('cerrar', 2, D('.01')), ('abrir', 3, D('.01'))])
        fases = [f.fase for f in r.fases]
        orden = ['comprobacion_umbral', 'liquidacion', 'liquidado', 'referencia_ciclo', 'prediccion', 'aplicacion']
        self.assertEqual([fases.index(f) for f in orden], sorted(fases.index(f) for f in orden))
        liquidado = next(f.mercado for f in r.fases if f.fase == 'liquidado')
        self.assertEqual((liquidado.abiertas, liquidado.magnitudes.pl), ((), 0))
        self.assertEqual(liquidado.eq_real, D('5.40'))
        self.assertEqual(liquidado.bn_acumulado, D('5.40'))
        self.assertEqual(r.ciclo_despues.eq_referencia, D('5.40'))
        self.assertEqual(r.despues.eq_real, D('5.28'))
        self.assertEqual(len(c.market.positions_closed[0].closes), 2)
        self.assertEqual(sum(f.fase == 'referencia_ciclo' for f in r.fases), 1)
        self.assertEqual(sum(f.fase == 'comprobacion_umbral' for f in r.fases), 1)
        self.assertTrue(all(o.timestamp == r.timestamp for o in r.operaciones))

    def test_p_t13_plano_sin_umbral_y_fin_sin_liquidacion(self):
        c = controlador(D('4'))
        with proveedor([resultado()]) as solves:
            registros = BackTestTracking(serie([1, 1]), c).ejecutar()
        self.assertEqual(len(solves), 1)
        self.assertEqual(len(c.ciclos), 1)
        self.assertEqual(c.ciclos[0].estado, 'activo')
        self.assertEqual(c.planes[0].vista.estado, 'activo')
        self.assertTrue(all(not r.operaciones for r in registros))

    def test_p_t13_plano_con_umbral_sin_inventar_cierres(self):
        c = controlador(direccion='BAJA')
        def cerrar_en_nuevo_plan(problema, bn):
            return resultado([posicion(k=-1, cierres=(cierre(0, P0+R, .01),))],
                             pl=0, bn=.88, eq=.88)
        with proveedor([abrir_buy, cerrar_en_nuevo_plan, mantener]) as solves:
            ejecutar(c)
            f = ejecutar(c, 11, P0+R)  # Fallo: no comprueba U. El nuevo k0 cierra por su propio plan.
            a = ejecutar(c, 12, P0)   # Acierto estando plano con BN=.88.
        self.assertEqual(len(solves), 3)
        self.assertIsNone(f.comprobacion_umbral)
        self.assertEqual(f.despues.abiertas, ())
        self.assertEqual(a.decision.accion, Action.CLOSE_AND_RESTART)
        self.assertEqual(a.operaciones, ())
        self.assertEqual(a.ciclo_despues.eq_referencia, D('.88'))
        self.assertEqual(a.despues.bn_acumulado, D('.88'))

    def test_p_t14_fuera_del_arbol_no_es_fallo(self):
        c = controlador()
        with proveedor([resultado()]) as solves:
            ejecutar(c)
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0+R/2)
        self.assertEqual(len(solves), 1)
        self.assertEqual(err.exception.record.observacion.evento, Event.ERROR)
        self.assertEqual(err.exception.record.operaciones, ())
        self.assertIsNone(err.exception.record.comprobacion_umbral)
        self.assertTrue(c.detenido)

    def test_p_t14_liquidacion_parcial_fallida_registra_prefijo_sin_reinicio(self):
        c = controlador()
        root = resultado([posicion(lots=.03), posicion('venta')], pl=-.48, eq=-.48)
        with proveedor([root]):
            ejecutar(c)
        cerrar = c.market.close_position
        def fallo_segundo(ticket, *args, **kwargs):
            if ticket == 2:
                raise RuntimeError('cierre inyectado')
            return cerrar(ticket, *args, **kwargs)
        with patch.object(c.market, 'close_position', side_effect=fallo_segundo):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0+R)
        r = err.exception.record
        self.assertEqual([(o.accion, o.ticket) for o in r.operaciones], [('cerrar', 1)])
        self.assertEqual(r.despues.bn_acumulado, D('2.64'))
        self.assertEqual([p.ticket for p in r.despues.abiertas], [2])
        self.assertNotIn('liquidado', [f.fase for f in r.fases])
        self.assertNotIn('referencia_ciclo', [f.fase for f in r.fases])
        self.assertEqual(c.ciclos[0].estado, 'error')
        with self.assertRaises(RuntimeError):
            ejecutar(c, 12)

    def test_p_t14_infactibilidad_despues_de_liquidar_no_es_reinicio_exitoso(self):
        c = controlador()
        with proveedor([abrir_buy]):
            a = ejecutar(c)
        with proveedor([None], status=pywraplp.Solver.INFEASIBLE):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0+R)
        r = err.exception.record
        self.assertEqual(r.despues.abiertas, ())
        self.assertEqual(r.despues.bn_acumulado, D('.88'))
        self.assertEqual([o.accion for o in r.operaciones], ['cerrar'])
        self.assertIsNone(r.plan_despues.resultado)
        self.assertNotEqual(r.plan_despues.vista.id, a.plan_despues.vista.id)
        self.assertEqual(r.plan_despues.status_solver, pywraplp.Solver.INFEASIBLE)
        self.assertEqual(r.ciclo_despues.estado, 'error')
        self.assertTrue(c.detenido)

    def test_p_t14_infactibilidad_tras_fallo_conserva_ciclo_y_hechos(self):
        c = controlador()
        with proveedor([abrir_buy]):
            a = ejecutar(c)
        with proveedor([None], status=pywraplp.Solver.INFEASIBLE):
            with self.assertRaises(TrackingExecutionError) as err:
                ejecutar(c, 11, P0-R)
        r = err.exception.record
        self.assertEqual(r.ciclo_despues.id, a.ciclo_despues.id)
        self.assertEqual(r.ciclo_despues.eq_referencia, D(0))
        self.assertEqual(r.ciclo_despues.estado, 'error')
        self.assertEqual(r.antes.abiertas, r.despues.abiertas)
        self.assertEqual(r.operaciones, ())
        self.assertIsNone(r.comprobacion_umbral)
        self.assertIsNone(r.plan_despues.resultado)
        self.assertNotEqual(r.plan_despues.vista.id, a.plan_despues.vista.id)
        with self.assertRaises(RuntimeError):
            ejecutar(c, 12)


class TestIntegracionProfitTarget(unittest.TestCase):
    def test_p_t15_varios_fallos_antes_de_agotar_horizonte_real(self):
        # Ampliación de cobertura sin cambiar U, estrategia ni restricciones.
        for direccion, acierto in (('SUBE', 1), ('BAJA', 0)):
            with self.subTest(direccion=direccion):
                c = controlador(D('4.00'), direccion)
                movimientos = [1-acierto]*3 + [acierto]*5
                with contadores(c, real=True) as (pred, tf, solves), \
                     patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')):
                    registros = BackTestTracking(serie(movimientos), c).ejecutar()
                nuevos = [r for r in registros if r.decision.accion != Action.EXECUTE_NODE]
                self.assertEqual((len(solves), pred.call_count, tf.call_count),
                                 (len(nuevos), len(nuevos), len(nuevos)))
                terminales = []
                for r in registros:
                    self.assertIsNone(r.error)
                    self.assertEqual(r.plan_despues.status_solver, pywraplp.Solver.OPTIMAL)
                    if r.observacion.evento == Event.FAILURE:
                        self.assertEqual(r.decision.accion, Action.REOPTIMIZE)
                        self.assertIsNone(r.comprobacion_umbral)
                    if r.decision.accion == Action.REOPTIMIZE:
                        self.assertEqual(r.ciclo_despues.id, r.ciclo_antes.id)
                        self.assertEqual(r.ciclo_despues.eq_referencia, r.ciclo_antes.eq_referencia)
                        self.assertEqual(r.plan_despues.posiciones_previas, r.antes.abiertas)
                        self.assertEqual(r.plan_despues.vista.nodos_ejecutados, (0,))
                    if r.observacion.evento == Event.SUCCESS:
                        delta = r.antes.eq_real-r.ciclo_antes.eq_referencia
                        self.assertEqual(r.comprobacion_umbral.delta_observado, delta)
                        if r.observacion.k == 5 and delta < D('4.00'):
                            terminales.append(r.indice_logico)
                            self.assertEqual(r.decision.accion, Action.REOPTIMIZE)
                            self.assertNotIn(5, r.plan_antes.vista.nodos_ejecutados)
                            self.assertEqual(r.plan_despues.vista.origen_i, r.i)
                # Si el solver no produce el evento buscado, informarlo sin fabricar decisiones.
                print(f'012D real U=4.00 {direccion} FFFAAAAA: instantes={len(registros)}, '
                      f'planes={len(nuevos)}, terminales_sin_umbral={terminales}, '
                      f'EQ_final={registros[-1].despues.eq_real}', flush=True)

    def test_p_t15_reales_u_bajo_alto_aciertos_fallos_y_aislamiento(self):
        ids = set()
        for u in (D('.88'), D('4.00')):
            for direccion, acierto in (('SUBE', 1), ('BAJA', 0)):
                for patron in ('AAAAAA', 'FAAAAAA'):
                    with self.subTest(u=u, direccion=direccion, patron=patron):
                        movimientos = [acierto if e == 'A' else 1-acierto for e in patron]
                        c, datos = controlador(u, direccion), serie(movimientos)
                        mercado = c.market
                        with contadores(c, real=True) as (pred, tf, solves), \
                             patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')):
                            registros = BackTestTracking(datos, c).ejecutar()
                        self.assertEqual(len(registros), len(patron)+1)
                        nuevos = [r for r in registros if r.decision.accion != Action.EXECUTE_NODE]
                        self.assertEqual((len(solves), pred.call_count, tf.call_count),
                                         (len(nuevos), len(nuevos), len(nuevos)))
                        self.assertIs(c.market, mercado)
                        self.assertNotIn(c.ejecucion_id, ids)
                        ids.add(c.ejecucion_id)
                        reinicios, terminales, fallos = [], [], []
                        for j, r in enumerate(registros):
                            self.assertIsNone(r.error)
                            self.assertEqual(r.i, 10+j)
                            self.assertEqual(r.historial, tuple(CandleSnapshot.of(v)
                                             for v in datos.velas()[r.i-10:r.i]))
                            self.assertTrue(all(v.timestamp < r.timestamp for v in r.historial))
                            self.assertEqual(r.plan_despues.status_solver, pywraplp.Solver.OPTIMAL)
                            self.assertIsNotNone(r.antes.eq_real)
                            self.assertIsNotNone(r.despues.eq_real)
                            if j == 0:
                                self.assertIsNone(r.comprobacion_umbral)
                                self.assertEqual(r.ciclo_despues.eq_referencia, r.antes.eq_real)
                            else:
                                previo = registros[j-1]
                                self.assertEqual(r.antes.abiertas, previo.despues.abiertas)
                                self.assertEqual(r.antes.bn_acumulado, previo.despues.bn_acumulado)
                                if r.observacion.evento == Event.SUCCESS:
                                    delta = r.antes.eq_real-r.ciclo_antes.eq_referencia
                                    self.assertEqual(r.comprobacion_umbral.delta_observado, delta)
                                    self.assertEqual(r.comprobacion_umbral.U, u)
                                    esperada = (Action.CLOSE_AND_RESTART if delta >= u else
                                                Action.REOPTIMIZE if r.observacion.k == 5 else Action.EXECUTE_NODE)
                                    self.assertEqual(r.decision.accion, esperada)
                                else:
                                    self.assertEqual(r.observacion.evento, Event.FAILURE)
                                    self.assertIsNone(r.comprobacion_umbral)
                                    self.assertEqual(r.decision.accion, Action.REOPTIMIZE)
                                    fallos.append(j)
                                if r.decision.accion == Action.CLOSE_AND_RESTART:
                                    reinicios.append(j)
                                    plano = next(f.mercado for f in r.fases if f.fase == 'liquidado')
                                    self.assertEqual(plano.abiertas, ())
                                    self.assertEqual(plano.magnitudes.pl, 0)
                                    self.assertEqual(plano.eq_real, r.antes.eq_real)
                                    self.assertEqual(plano.bn_acumulado, plano.eq_real)
                                    self.assertEqual(r.ciclo_despues.eq_referencia, plano.eq_real)
                                    self.assertNotEqual(r.ciclo_antes.id, r.ciclo_despues.id)
                                    self.assertEqual(r.plan_despues.posiciones_previas, ())
                                    self.assertEqual(sum(f.fase == 'referencia_ciclo' for f in r.fases), 1)
                                else:
                                    self.assertEqual(r.ciclo_despues.id, r.ciclo_antes.id)
                                    self.assertEqual(r.ciclo_despues.eq_referencia, r.ciclo_antes.eq_referencia)
                                    if r.observacion.evento == Event.SUCCESS and r.decision.accion == Action.REOPTIMIZE:
                                        terminales.append(j)
                            if r.decision.accion != Action.EXECUTE_NODE:
                                base = (next(f.mercado for f in r.fases if f.fase == 'liquidado')
                                        if r.decision.accion == Action.CLOSE_AND_RESTART else r.antes)
                                self.assertEqual(r.plan_despues.trayectoria_fallo,
                                                 tuple(round(base.magnitudes.eq+x, 4) for x in (-1.12, -.24, 0, 0, 0)))
                                self.assertIsNone(r.plan_despues.trayectoria_acierto)
                                self.assertEqual(r.plan_despues.vista.nodos_ejecutados, (0,))
                        self.assertEqual(len(c.ciclos), 1+len(reinicios))
                        self.assertEqual(len(c.planes), len(nuevos))
                        self.assertEqual(c.ciclos[-1].estado, 'activo')
                        print(f'012D real U={u} {direccion} {patron}: instantes={len(registros)}, '
                              f'planes={len(nuevos)}, reinicios={reinicios}, terminales_sin_umbral={terminales}, '
                              f'fallos={fallos}, EQ_final={registros[-1].despues.eq_real}', flush=True)
        self.assertEqual(len(ids), 8)


if __name__ == '__main__':
    unittest.main()
