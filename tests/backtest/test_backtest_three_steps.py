"""Integración real SPEC-011A: objetivo SUMA confirmado por el propietario."""

from contextlib import redirect_stdout
from datetime import datetime
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ortools.linear_solver import pywraplp
from back_test.backtest import BackTest
from back_test.serie_velas_simple import SerieVelasSimple
from drawing.forex_drawing import ForexDrawing
from drawing.equity_drawing import EquityDrawing
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from market import Buy, Price
from mcpa.controlador import ControladorMPC
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia import PredictorFijo


SPREAD, R, Q, P0 = map(D, ('.00012', '.00100', '.00001', '1.25000'))
T0 = datetime(2026, 12, 24, 8)
TOL = 1e-6
LOT_TOL = 1e-8


def precio(bid):
    return Price(bid, bid + SPREAD)


def preparar(movimientos=(1, 1), direccion='SUBE', ciclos=3, auxiliar=1):
    # 10 movimientos previos de suma cero: el primer bid efectivo es 1.25000.
    secuencia = [1, 0] * 5 + list(movimientos[:ciclos-1]) + [auxiliar] * 5
    serie = SerieVelasSimple(p0=P0, secuencia=secuencia, spread=SPREAD, step=R,
                            t0=T0, intervalo=1)
    c = ControladorMPC(
        PredictorFijo([direccion] * 5, R, SPREAD), None, TrayectoriaFalloPropuesta(),
        5, SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
    )
    return BackTest(serie, c, n_historico=10, debug=False), c


def ejecutar(bt):
    # Ningún componente de cálculo se sustituye. show prohibido acredita modo sin GUI.
    with patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI en integración')), \
         redirect_stdout(StringIO()):
        return bt.ejecutar()


def posiciones(datos):
    return [(p.ticket, 'compra' if isinstance(p, Buy) else 'venta', p.open, p.lots_open)
            for p in datos]


def pl_manual(datos, p):
    # Independiente de Position.pl y Market.magnitudes.
    return sum((x.lots_open * ((p.bid-x.open) if isinstance(x, Buy) else (x.open-p.ask)) / Q
                for x in datos), D(0))


class TestBacktestReal(unittest.TestCase):
    def comprobar_ciclo(self, e):
        self.assertEqual(e.fase, 'ejecutado')
        self.assertEqual(e.status_solver, pywraplp.Solver.OPTIMAL)
        self.assertIsNone(e.error)
        self.assertIsNotNone(e.problema)
        self.assertIsNotNone(e.resultado)
        self.assertIsNone(e.trayectoria_acierto)
        self.assertIsNone(e.problema.trayectoria_acierto)
        self.assertEqual(e.trayectoria_fallo,
                         [round(e.eq_antes_operar+b, 4) for b in (-1.12, -.24, 0, 0, 0)])
        self.assertEqual(e.configuracion['estrategia']['parametros']['_objetivo'], 'SUMA')
        self.assertAlmostEqual(e.pl_antes_operar,
                               float(pl_manual(e.posiciones_abiertas, e.precio_actual)), delta=TOL)
        self.assertAlmostEqual(e.pl_despues_operar,
                               float(pl_manual(e.posiciones_despues, e.precio_actual)), delta=TOL)
        self.assertAlmostEqual(e.eq_antes_operar, e.bn_acumulado_antes+e.pl_antes_operar, delta=TOL)
        self.assertAlmostEqual(e.eq_despues_operar, e.bn_acumulado_despues+e.pl_despues_operar, delta=TOL)
        r = e.resultado
        # Los datos de referencia están en puntos enteros y lotes .01: las
        # magnitudes exactas son centésimas. No se necesita la cota genérica .005.
        self.assertAlmostEqual(e.pl_despues_operar, r.pl0, delta=TOL)
        self.assertAlmostEqual(e.bn_acumulado_despues-e.bn_acumulado_antes, r.bn0, delta=TOL)
        self.assertAlmostEqual(e.eq_despues_operar, r.eq0, delta=TOL)
        self.assertAlmostEqual(float(e.bn_al_cerrar), r.bn0, delta=TOL)
        objetivo = sum(r.magnitudes[k, 'a'].eq_sin_redondear for k in range(1, 6))
        self.assertAlmostEqual(r.objetivo, round(objetivo, 2), delta=TOL)
        for k, piso in enumerate(e.trayectoria_fallo, 1):
            self.assertGreaterEqual(r.magnitudes[k, 'f'].eq_sin_redondear+TOL, piso)
            if k >= 2:
                self.assertGreaterEqual(r.magnitudes[k, 'a'].eq_sin_redondear+TOL,
                                        r.magnitudes[k, 'f'].eq_sin_redondear)

        # El inventario posterior se reconstruye desde las decisiones k=0,
        # sin usar el aplicador del controlador ni contabilizar planes futuros.
        inventario = {t: [lado, apertura, lots] for t, lado, apertura, lots in posiciones(e.posiciones_abiertas)}
        tickets = iter(sorted(inventario))
        previas = {}
        aperturas_esperadas = []
        cierres_esperados = []
        for p in r.posiciones:
            if p.instante_apertura == -1:
                t = next(tickets)
                previas[t] = p
                for cierre in p.cierres:
                    if cierre.instante == 0:
                        cierres_esperados.append((t, cierre.lotes))
                        inventario[t][2] -= D(str(round(cierre.lotes, 10)))
            elif p.instante_apertura == 0:
                aperturas_esperadas.append((p.tipo, p.precio_apertura, p.lotes_apertura))
        self.assertEqual(len([o for o in e.operaciones if o.accion == 'abrir']), len(aperturas_esperadas))
        self.assertEqual(len([o for o in e.operaciones if o.accion == 'cerrar']), len(cierres_esperados))
        bn_realizado = D(0)
        for o in e.operaciones:
            if o.accion == 'abrir':
                lado, apertura, lots = aperturas_esperadas.pop(0)
                self.assertEqual((o.tipo, o.precio), (lado, apertura))
                self.assertAlmostEqual(float(o.lotes), lots, delta=LOT_TOL)
                inventario[o.ticket] = [o.tipo, o.precio, o.lotes]
            else:
                t, lots = cierres_esperados.pop(0)
                self.assertEqual(o.ticket, t)
                self.assertAlmostEqual(float(o.lotes), lots, delta=LOT_TOL)
                p = previas[t]
                bn_realizado += o.lotes * ((o.precio-p.precio_apertura) if o.tipo == 'compra'
                                          else (p.precio_apertura-o.precio)) / Q
        self.assertAlmostEqual(e.bn_acumulado_despues-e.bn_acumulado_antes, float(bn_realizado), delta=TOL)
        esperado = sorted((t, *v) for t, v in inventario.items() if v[2] > 0)
        self.assertEqual(posiciones(e.posiciones_despues), esperado)

    def comprobar_escenario(self, bt, c, movimientos, direccion):
        self.assertEqual(len(bt.intentos), 3)
        self.assertEqual(len(c.estados), 3)
        bids = [P0]
        for m in movimientos:
            bids.append(bids[-1]+(R if m else -R))
        self.assertEqual([e.precio_actual.bid for e in bt.intentos], bids)
        for i, e in enumerate(bt.intentos):
            self.assertEqual((e.indice_logico, e.instante), (i, i+10))
            self.assertEqual(e.timestamp, bt._serie.velas()[i+10].timestamp)
            self.comprobar_ciclo(e)
            if i == 0:
                self.assertIsNone(e.rama_anterior_observada)
            else:
                anterior = bt.intentos[i-1]
                self.assertEqual(e.bn_acumulado_antes, anterior.bn_acumulado_despues)
                self.assertEqual(posiciones(e.posiciones_abiertas), posiciones(anterior.posiciones_despues))
                acierto = movimientos[i-1] == (1 if direccion == 'SUBE' else 0)
                self.assertEqual(e.rama_anterior_observada, 'a' if acierto else 'f')
        # El final solo valora: no hay cuarto ciclo ni liquidación artificial.
        self.assertEqual(posiciones(c.market.positions_open), posiciones(bt.intentos[-1].posiciones_despues))

    def test_bt_i01_un_ciclo_real(self):
        bt, c = preparar(ciclos=1)
        estados = ejecutar(bt)
        self.assertIs(estados, c.estados)
        self.assertEqual(len(bt.intentos), 1)
        self.assertEqual(len(estados), 1)
        self.comprobar_ciclo(bt.intentos[0])

    def test_bt_i02_tres_ciclos_bt01_sube(self):
        bt, c = preparar()
        ejecutar(bt)
        self.comprobar_escenario(bt, c, (1, 1), 'SUBE')

    def test_bt_i03_ocho_microejecuciones_24_intentos(self):
        total = 0
        for caso, movimientos in (('BT01', (1, 1)), ('BT02', (1, 0)),
                                 ('BT03', (0, 1)), ('BT04', (0, 0))):
            for direccion in ('SUBE', 'BAJA'):
                with self.subTest(caso=caso, predictor=direccion):
                    bt, c = preparar(movimientos, direccion)
                    ejecutar(bt)
                    self.comprobar_escenario(bt, c, movimientos, direccion)
                    total += len(bt.intentos)
        self.assertEqual(total, 24)

    def test_bt_i04_prefijo_igual_futuro_distinto(self):
        ejecuciones = []
        for movimientos, auxiliar in (((1, 1), 1), ((0, 0), 0)):
            bt, c = preparar(movimientos, auxiliar=auxiliar)
            ejecutar(bt)
            ejecuciones.append(bt.intentos[0])
        a, b = ejecuciones
        self.assertEqual([(v.timestamp, v.close.bid) for v in a.historial],
                         [(v.timestamp, v.close.bid) for v in b.historial])
        for atributo in ('precios_acierto', 'precios_fallo'):
            self.assertEqual([(p.bid, p.ask) for p in getattr(a, atributo)],
                             [(p.bid, p.ask) for p in getattr(b, atributo)])
        self.assertEqual(a.trayectoria_fallo, b.trayectoria_fallo)
        self.assertEqual(a.problema.posiciones_pasadas, b.problema.posiciones_pasadas)
        self.assertAlmostEqual(a.resultado.objetivo, b.resultado.objetivo, delta=TOL)
        # Se comparan entradas y valor óptimo; los calendarios pueden empatar.
        self.comprobar_ciclo(a)
        self.comprobar_ciclo(b)

    def test_bt_i05_bn_y_posiciones_iniciales_reales(self):
        bt, c = preparar()
        b = c.market.open_buy(precio(P0), D('.02'), T0)
        c.market.close_position(b.ticket, precio(P0+R), T0, D('.01'))
        c.market.open_sell(precio(P0+R), D('.01'), T0)
        ejecutar(bt)
        self.assertEqual(bt.intentos[0].bn_acumulado_antes, .88)
        self.assertEqual(len(bt.intentos[0].posiciones_abiertas), 2)
        self.comprobar_escenario(bt, c, (1, 1), 'SUBE')

    def test_bt_i06_repeticion_desde_estado_limpio(self):
        valores = []
        for _ in range(2):
            bt, c = preparar((1, 0), 'BAJA')
            self.assertEqual(c.market.positions_open, [])
            self.assertEqual(c.market.bn_acumulado, 0)
            ejecutar(bt)
            self.comprobar_escenario(bt, c, (1, 0), 'BAJA')
            valores.append([e.resultado.objetivo for e in bt.intentos])
        # Primer estado idéntico implica mismo óptimo. Después de un empate,
        # decisiones distintas podrían cambiar los estados de ciclos posteriores.
        self.assertAlmostEqual(valores[0][0], valores[1][0], delta=TOL)

    def test_bt_i07_figuras_reconstruidas_sin_gui(self):
        import matplotlib.pyplot as plt
        bt, c = preparar()
        ejecutar(bt)
        with TemporaryDirectory() as carpeta, \
             patch('matplotlib.pyplot.show', side_effect=AssertionError('show')):
            for i, e in enumerate(bt.intentos):
                destino = Path(carpeta) / f'ciclo_{i}.png'
                figura = ForexDrawing().draw(e.problema, e.resultado, mostrar=False, guardar_en=str(destino))
                try:
                    self.assertTrue(destino.exists())
                    self.assertGreater(destino.stat().st_size, 0)
                finally:
                    plt.close(figura)
            destino = Path(carpeta) / 'equity.png'
            figura = EquityDrawing().draw_evolucion(c.estados, mostrar=False, guardar_en=str(destino))
            try:
                self.assertTrue(destino.exists())
                self.assertEqual(len(figura.axes[0].lines[0].get_xdata()), 3)
                self.assertEqual(list(figura.axes[0].lines[0].get_ydata()),
                                 [e.eq_despues_operar for e in c.estados])
            finally:
                plt.close(figura)
