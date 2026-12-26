from datetime import datetime
from decimal import Decimal as D
import unittest
from unittest.mock import patch
from contextlib import contextmanager, redirect_stdout
from io import StringIO

from ortools.linear_solver import pywraplp
from back_test.backtest import BackTest
from back_test.serie_velas_simple import SerieVelasSimple

from common import Candle
from lp_model import EstrategiaCustom
from lp_model.differences_solver import DifferencesSolver
from lp_model.resultado import (ProblemaSolver, ResultadoSolver, MagnitudesEscenario,
                                PosicionResultado, CierreResultado)
from market import Price
from mcpa.controlador import ControladorMPC
from mcpa.adaptador_lp import AdaptadorLP
from mcpa.estado import EstadoControlador
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia.predictor_simple import PredictorSimple
from predict_ia.predictor_fijo import PredictorFijo


SPREAD, R, P0 = D('.00012'), D('.00100'), D('1.25000')
T0 = datetime(2026, 12, 24, 8)


def precio(bid=P0):
    bid = D(bid)
    return Price(bid, bid + SPREAD)


def controlador(debug=False, ta=None):
    # Estrategia existente, no ejecutada: estos son contratos con solver doble.
    return ControladorMPC(PredictorFijo(['SUBE'] * 5, R, SPREAD), ta,
                          TrayectoriaFalloPropuesta(), 5, SPREAD,
                          EstrategiaCustom(), debug=debug)


def resultado(posiciones=(), pl=0, bn=0, eq=0):
    return ResultadoSolver(0, pl, bn, eq,
                           {(k, s): MagnitudesEscenario(0, 0, 0)
                            for k in range(1, 6) for s in ('a', 'f')}, tuple(posiciones))


def apertura(tipo='compra', lotes=.01, k=0, p=None, cierres=()):
    p = p or precio()
    return PosicionResultado(tipo, k, None if k == 0 else 'a',
                             p.ask if tipo == 'compra' else p.bid, lotes, tuple(cierres))


def previa(pos, cierres=()):
    from market import Buy
    return PosicionResultado('compra' if isinstance(pos, Buy) else 'venta', -1, None,
                             pos.open, float(pos.lots_open), tuple(cierres))


@contextmanager
def solver_controlado(res, status=pywraplp.Solver.OPTIMAL, observar=None):
    """Doble explícito; nunca se presenta su DTO como solución optimizada."""
    def resolver(solver, trayectoria_acierto, trayectoria_fallo, bn_acumulado, verbose):
        if observar:
            observar(solver, trayectoria_acierto, trayectoria_fallo, bn_acumulado)
        solver._ultimo_status = status
        solver._ultimo_problema = ProblemaSolver(
            solver._precio_inicial, tuple(solver._precios_acierto), tuple(solver._precios_fallo),
            None if trayectoria_acierto is None else tuple(trayectoria_acierto),
            None if trayectoria_fallo is None else tuple(trayectoria_fallo),
            tuple(solver._posiciones_pasadas))
        valor = res() if callable(res) else res
        return None if valor is None else (solver.ultimo_problema, valor)
    with patch.object(DifferencesSolver, 'solve', autospec=True, side_effect=resolver):
        yield


class TestContratosCiclo(unittest.TestCase):
    def ejecutar(self, c, res, p=None):
        with solver_controlado(res):
            return c.ejecutar(10, p or precio(), T0, [])

    def test_bt_t04_backtest_historial_causal_indices_y_timestamps(self):
        serie = SerieVelasSimple(p0=P0, secuencia=[1, 0] * 5 + [1, 0] + [1] * 5,
                                spread=SPREAD, step=R, t0=T0, intervalo=1)
        velas = serie.velas()
        c = controlador()
        bt = BackTest(serie, c, n_historico=10, debug=False)
        entradas = []
        predecir = c._predictor.predecir
        def observar(historial, actual, n):
            entradas.append((list(historial), actual, n))
            return predecir(historial, actual, n)
        with patch.object(c._predictor, 'predecir', side_effect=observar), \
             solver_controlado(None, pywraplp.Solver.INFEASIBLE), redirect_stdout(StringIO()):
            self.assertEqual(bt.ejecutar(), [])
        self.assertEqual(len(bt.intentos), 3)
        for i, (e, (hist, actual, n)) in enumerate(zip(bt.intentos, entradas), 10):
            self.assertEqual(hist, velas[i-10:i])
            self.assertNotIn(velas[i], hist)
            self.assertIs(actual, velas[i-1].close)
            self.assertEqual((e.instante, e.indice_logico, e.timestamp, n),
                             (i, i-10, velas[i].timestamp, 5))
        self.assertEqual([e.precio_actual.bid for e in bt.intentos],
                         [P0, P0+R, P0])

    def test_bt_t05_orden_de_llamadas(self):
        c = controlador()
        eventos = []
        def observar(nombre, funcion):
            def llamada(*args, **kwargs):
                eventos.append(nombre)
                return funcion(*args, **kwargs)
            return llamada
        with patch.object(c.market, 'magnitudes', side_effect=observar('valorar', c.market.magnitudes)), \
             patch.object(c._predictor, 'predecir', side_effect=observar('predecir', c._predictor.predecir)), \
             patch.object(c._trayectoria_fallo, 'calcular', side_effect=observar('trayectoria', c._trayectoria_fallo.calcular)), \
             patch('mcpa.controlador.AdaptadorLP.traducir', side_effect=observar('adaptar', AdaptadorLP.traducir)), \
             patch.object(c.market, 'open_buy', side_effect=observar('abrir', c.market.open_buy)), \
             solver_controlado(resultado([apertura()], pl=-.12, eq=-.12),
                               observar=lambda *args: eventos.append('resolver')):
            c.ejecutar(10, precio(), T0, [])
        self.assertEqual(eventos, ['valorar', 'predecir', 'trayectoria', 'adaptar',
                                  'resolver', 'abrir', 'valorar'])

    def test_bt_t06_previas_y_bn_no_nulo(self):
        c = controlador()
        b = c.market.open_buy(precio(), D('.02'), T0)
        c.market.close_position(b.ticket, precio(P0+R), T0, D('.01'))
        s = c.market.open_sell(precio(), D('.03'), T0)
        def observar(solver, ta, tf, bn):
            self.assertEqual(bn, .88)
            self.assertIsNone(ta)
            self.assertEqual([(p.ticket, p.open, p.lots_max) for p in solver._posiciones_pasadas],
                             [(b.ticket, b.open, .01), (s.ticket, s.open, .03)])
            self.assertEqual([type(p).__name__ for p in solver._posiciones_pasadas],
                             ['CompraPasada', 'VentaPasada'])
        with solver_controlado(resultado([previa(b), previa(s)]), observar=observar):
            _, _, e = c.ejecutar(10, precio(), T0, [])
        self.assertEqual(e.bn_acumulado_antes, .88)
        self.assertEqual(e.bn_acumulado_despues, .88)

    def test_bt_t07_compra_y_venta_oraculos_manuales(self):
        for tipo, direccion in (('compra', 1), ('venta', -1)):
            with self.subTest(tipo=tipo):
                c = controlador()
                _, r, e = self.ejecutar(c, resultado([apertura(tipo)], pl=-.12, eq=-.12))
                self.assertEqual(e.pl_antes_operar, 0)
                self.assertEqual(e.pl_despues_operar, r.pl0)
                self.assertEqual(e.eq_despues_operar, -.12)
                self.assertEqual(c.market.magnitudes(precio(P0+direccion*R)).pl, .88)
                self.assertEqual(c.market.magnitudes(precio(P0+2*direccion*R)).pl, 1.88)
                self.assertEqual(c.market.magnitudes(precio(P0-direccion*R)).pl, -1.12)
                self.assertEqual(len(e.operaciones), 1)
                op = e.operaciones[0]
                self.assertEqual((op.accion, op.tipo, op.lotes, op.precio),
                                 ('abrir', tipo, D('.01'), precio().ask if tipo == 'compra' else P0))

    def test_bt_t08_t09_parcial_total_y_no_retransmitir_cerradas(self):
        for tipo in ('compra', 'venta'):
            with self.subTest(tipo=tipo):
                c = controlador()
                pos = (c.market.open_buy if tipo == 'compra' else c.market.open_sell)(precio(), D('.02'), T0)
                p = precio(P0+R if tipo == 'compra' else P0-R)
                valor = pos.close_price(p)
                res = resultado([previa(pos, [CierreResultado(0, None, valor, .01)])],
                                pl=.88, bn=.88, eq=1.76)
                _, _, e0 = self.ejecutar(c, res, p)
                self.assertEqual((pos.ticket, pos.open, pos.lots_open),
                                 (1, precio().ask if tipo == 'compra' else P0, D('.01')))
                self.assertEqual((e0.bn_acumulado_despues, e0.pl_despues_operar,
                                  e0.eq_despues_operar), (.88, .88, 1.76))
                res = resultado([previa(pos, [CierreResultado(0, None, valor, .01)])], bn=.88, eq=1.76)
                self.ejecutar(c, res, p)
                self.assertEqual(c.market.positions_open, [])
                self.assertEqual(c.market.positions_closed[0].ticket, 1)
                self.assertEqual(c.market.bn_acumulado, D('1.76'))
                self.assertEqual(e0.posiciones_abiertas[0].lots_open, D('.02'))
                self.assertEqual(e0.posiciones_despues[0].lots_open, D('.01'))
                def observar(s, *args):
                    self.assertEqual(s._posiciones_pasadas, [])
                with solver_controlado(resultado(eq=1.76), observar=observar):
                    c.ejecutar(12, p, T0, [])

    def test_bt_t10_varios_tickets_y_rechazo_de_orden_incorrecto(self):
        c = controlador()
        b = c.market.open_buy(precio(), D('.02'), T0)
        s = c.market.open_sell(precio(P0+R), D('.03'), T0)
        b2 = c.market.open_buy(precio(P0-R), D('.04'), T0)
        p = precio(P0+2*R)
        entradas = [previa(pos, [CierreResultado(0, None, pos.close_price(p), lots)])
                    for pos, lots in ((b, .01), (s, .03), (b2, .02))]
        with self.assertRaisesRegex(ValueError, 'ticket'):
            c._aplicar_decisiones_k0(resultado(list(reversed(entradas))), [1, 2, 3], p, T0)
        self.assertEqual([x.lots_open for x in c.market.positions_open], [D('.02'), D('.03'), D('.04')])
        self.ejecutar(c, resultado(entradas), p)
        self.assertEqual([(x.ticket, x.lots_open) for x in c.market.positions_open], [(1, D('.01')), (3, D('.02'))])
        self.assertEqual([x.ticket for x in c.market.positions_closed], [2])

    def test_bt_t11_solo_k0_futuros_no_son_ordenes(self):
        c = controlador()
        p = c.market.open_buy(precio(), D('.02'), T0)
        planes = [previa(p, [CierreResultado(1, 'a', P0+R, .02)]),
                  apertura('venta'), apertura('compra', .1, k=1)]
        self.ejecutar(c, resultado(planes))
        self.assertEqual([(x.ticket, x.lots_open) for x in c.market.positions_open], [(1, D('.02')), (2, D('.01'))])
        self.assertEqual(len(c.intentos[0].operaciones), 1)
        self.assertEqual(p.closes, [])
        self.assertFalse(hasattr(c, '_plan_activo'))

    def test_bt_t12_sin_operaciones_conserva_y_revalora(self):
        c = controlador()
        b = c.market.open_buy(precio(), D('.01'), T0)
        _, _, e = self.ejecutar(c, resultado([previa(b)], pl=.88, eq=.88), precio(P0+R))
        self.assertEqual((e.pl_antes_operar, e.pl_despues_operar), (.88, .88))
        self.assertEqual(e.operaciones, [])
        self.assertEqual(b.lots_open, D('.01'))

    def test_bt_t12_aperturas_y_cierres_cero_son_noop(self):
        c = controlador()
        b = c.market.open_buy(precio(), D('.01'), T0)
        plan = resultado([apertura(lotes=0), apertura('venta', lotes=0),
                          previa(b, [CierreResultado(0, None, P0, 0)])])
        _, _, e = self.ejecutar(c, plan)
        self.assertEqual(e.operaciones, [])
        self.assertEqual([(p.ticket, p.lots_open) for p in c.market.positions_open], [(1, D('.01'))])
        self.assertEqual(c.market.bn_acumulado, 0)

    def test_bt_t13_infactible_errores_y_no_reusar_resultado(self):
        c = controlador()
        self.ejecutar(c, resultado([apertura()]))
        with solver_controlado(None, pywraplp.Solver.INFEASIBLE):
            self.assertIsNone(c.ejecutar(11, precio(P0-R), T0, []))
        self.assertEqual((len(c.intentos), len(c.estados)), (2, 1))
        self.assertIs(c.ultimo_estado, c.estados[0])
        e = c.intentos[-1]
        self.assertEqual((e.motivo, e.pl_antes_operar, e.pl_despues_operar), ('INFEASIBLE', -1.12, -1.12))
        self.assertIsNone(e.resultado)
        self.assertIsNotNone(e.problema)
        self.assertEqual(e.operaciones, [])
        with patch.object(DifferencesSolver, 'solve', side_effect=RuntimeError('backend roto')):
            with self.assertRaisesRegex(RuntimeError, 'backend roto'):
                c.ejecutar(12, precio(), T0, [])
        self.assertIn('backend roto', c.intentos[-1].error)
        with solver_controlado(None, pywraplp.Solver.ABNORMAL):
            with self.assertRaises(RuntimeError):
                c.ejecutar(13, precio(), T0, [])
        self.assertEqual(c.intentos[-1].status_solver, pywraplp.Solver.ABNORMAL)

    def test_bt_t13_errores_entrada_y_aplicacion_parcial_visibles(self):
        c = controlador()
        with patch.object(c._predictor, 'predecir', side_effect=ValueError('entrada incorrecta')):
            with self.assertRaisesRegex(ValueError, 'entrada incorrecta'):
                c.ejecutar(10, precio(), T0, [])
        self.assertEqual(c.intentos[-1].fase, 'error')
        self.assertIsNone(c.intentos[-1].resultado)
        with solver_controlado(resultado([apertura(), apertura('venta')])), \
             patch.object(c.market, 'open_sell', side_effect=RuntimeError('ejecucion interrumpida')):
            with self.assertRaisesRegex(RuntimeError, 'ejecucion interrumpida'):
                c.ejecutar(11, precio(), T0, [])
        e = c.intentos[-1]
        self.assertEqual(e.fase, 'error')
        self.assertEqual(len(e.operaciones), 1)
        self.assertEqual(len(e.posiciones_despues), 1)
        self.assertEqual(e.pl_despues_operar, -.12)
        self.assertEqual(c.estados, [])

    def test_error_valoracion_posterior_no_registra_ciclo_correcto(self):
        from market.market import MagnitudesMarket
        c = controlador()
        with solver_controlado(resultado()), \
             patch.object(c.market, 'magnitudes', side_effect=[
                 MagnitudesMarket(0, 0, 0), RuntimeError('valoracion interrumpida')]):
            with self.assertRaisesRegex(RuntimeError, 'valoracion interrumpida'):
                c.ejecutar(10, precio(), T0, [])
        self.assertEqual(c.estados, [])
        self.assertEqual(c.intentos[0].fase, 'error')
        self.assertIn('valoracion interrumpida', c.intentos[0].error)
        self.assertIsNone(c.intentos[0].eq_despues_operar)

    def test_bt_t14_ausencia_ceros_y_trayectorias_explicitas(self):
        from unittest.mock import Mock
        for ta in (None, [0.0]*5, [-1., 0., 1., 2., 3.]):
            with self.subTest(ta=ta):
                calculador = None if ta is None else Mock(calcular=Mock(return_value=ta))
                c = controlador(ta=calculador)
                tf = [0.0, -1., 0., 1., 0.]
                with patch.object(c._trayectoria_fallo, 'calcular', return_value=tf), \
                     solver_controlado(None, pywraplp.Solver.INFEASIBLE,
                                       observar=lambda s, a, f, bn: (self.assertIs(a, ta), self.assertIs(f, tf))):
                    c.ejecutar(10, precio(), T0, [])
                self.assertEqual(c.intentos[0].trayectoria_acierto, ta)
                self.assertEqual(c.intentos[0].trayectoria_fallo, tf)
        c = controlador()
        c._trayectoria_fallo = None
        with solver_controlado(None, pywraplp.Solver.INFEASIBLE,
                               observar=lambda s, a, f, bn: (self.assertIsNone(a), self.assertIsNone(f))):
            c.ejecutar(10, precio(), T0, [])
        self.assertIsNone(c.intentos[0].trayectoria_fallo)

    def test_bt_t16_sin_gui_captura_y_factible_no_optimo(self):
        c = controlador()
        with solver_controlado(resultado(), pywraplp.Solver.FEASIBLE), \
             patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')), \
             patch('mcpa.controlador.ForexDrawing.draw', side_effect=AssertionError('dibujo')), \
             patch('mcpa.controlador.PredictorDrawing.draw', side_effect=AssertionError('dibujo')):
            _, r, e = c.ejecutar(10, precio(), T0, [])
        self.assertIs(e.resultado, r)
        self.assertIsNotNone(e.problema)
        self.assertEqual(e.motivo, 'FEASIBLE')
        self.assertEqual(e.fase, 'ejecutado')

    def test_bt_t16_dibujo_interactivo_antes_de_k0(self):
        c = controlador(debug=True)
        def dibujar(*args, **kwargs):
            self.assertEqual(c.market.positions_open, [])
            self.assertIsNotNone(c.intentos[-1].resultado)
        with solver_controlado(resultado([apertura()])), \
             patch('mcpa.controlador.ForexDrawing.draw', side_effect=dibujar) as forex, \
             patch('mcpa.controlador.PredictorDrawing.draw') as predictor:
            c.ejecutar(10, precio(), T0, [])
        forex.assert_called_once()
        predictor.assert_called_once()
        self.assertEqual(len(c.market.positions_open), 1)

    def test_rechaza_cantidades_invalidas_antes_de_operar(self):
        c = controlador()
        b = c.market.open_buy(precio(), D('.01'), T0)
        for cantidad in (-.01, float('nan'), .02):
            res = resultado([apertura('venta'), previa(b, [CierreResultado(0, None, P0, cantidad)])])
            with self.subTest(cantidad=cantidad), self.assertRaises(ValueError):
                c._aplicar_decisiones_k0(res, [1], precio(), T0)
            self.assertEqual(len(c.market.positions_open), 1)
            self.assertEqual(b.lots_open, D('.01'))
        with self.assertRaisesRegex(ValueError, 'duplicada'):
            c._aplicar_decisiones_k0(resultado([apertura(), apertura(), previa(b)]), [1], precio(), T0)
        self.assertEqual(len(c.market.positions_open), 1)


class TestRegresionesCiclo(unittest.TestCase):
    def test_bt_t13_none_se_registra_sin_velas_futuras(self):
        c = ControladorMPC(PredictorSimple(D('.00012')), None,
                           TrayectoriaFalloPropuesta(), 5, D('.00012'), EstrategiaCustom())
        p = Price(D('1.25'), D('1.25012'))
        with patch('mcpa.controlador.DifferencesSolver.solve', return_value=None):
            self.assertIsNone(c.ejecutar(10, p, datetime(2026, 1, 1), []))
        self.assertEqual(len(c.intentos), 1)
        self.assertEqual(c.estados, [])
        self.assertIsNone(c.intentos[0].resultado)

    def test_bt_t15_snapshot_no_cambia_tras_cierre(self):
        c = ControladorMPC(PredictorSimple(D('.00012')), None,
                           TrayectoriaFalloPropuesta(), 5, D('.00012'), EstrategiaCustom())
        p = Price(D('1.25'), D('1.25012'))
        t = datetime(2026, 1, 1)
        pos = c.market.open_buy(p, D('.02'), t)
        vela = Candle(t, p, p, p, p, 1)
        e = EstadoControlador(0, p, [vela], c.market.positions_open)
        c.market.close_position(pos.ticket, p, t, D('.01'))
        self.assertEqual(e.posiciones_abiertas[0].lots_open, D('.02'))
        self.assertEqual(e.posiciones_abiertas[0].closes, [])
