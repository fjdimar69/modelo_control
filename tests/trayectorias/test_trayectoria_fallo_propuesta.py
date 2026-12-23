"""Contrato de suelos relativos al equity actual, con y sin inventario."""

from datetime import datetime
from decimal import Decimal as D
import unittest
from unittest.mock import patch

from market import Buy, Sell, Price
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta


class TestTrayectoriaFalloPropuesta(unittest.TestCase):
    def setUp(self):
        self.trayectoria = TrayectoriaFalloPropuesta()
        self.precio = Price(D('1.25000'), D('1.25012'))

    def calcular(self, equity, n=5, trades=None):
        return self.trayectoria.calcular(
            equity, 10, n, [], [], self.precio, open_trades=trades)

    def test_referencia_sin_operaciones(self):
        for trades in (None, []):
            with self.subTest(trades=trades):
                self.assertEqual(self.calcular(0, trades=trades),
                                 [-1.12, -0.24, 0, 0, 0])

    def test_equity_positivo_y_negativo(self):
        self.assertEqual(self.calcular(5), [3.88, 4.76, 5, 5, 5])
        self.assertEqual(self.calcular(-2), [-3.12, -2.24, -2, -2, -2])

    def test_horizontes(self):
        for n, esperado in ((-1, []), (0, []), (1, [-1.12]),
                            (2, [-1.12, -0.24]),
                            (7, [-1.12, -0.24, 0, 0, 0, 0, 0])):
            with self.subTest(n=n):
                self.assertEqual(self.calcular(0, n=n), esperado)

    def test_posiciones_no_se_revaloran_ni_mutan(self):
        trades = [Buy(1, self.precio, datetime(2026, 1, 1), D('.01')),
                  Sell(2, self.precio, datetime(2026, 1, 1), D('.02'))]
        estado = [(p.lots_open, p.open, p.closes) for p in trades]
        # Equity recibido: BN=5 más PL=-0.36. No se debe sumar PL otra vez.
        equity = D('5') + sum((p.pl(self.precio) for p in trades), D('0'))
        self.assertEqual(equity, D('4.64'))
        with patch.object(Buy, 'pl', side_effect=AssertionError('Revaloración')), \
             patch.object(Sell, 'pl', side_effect=AssertionError('Revaloración')):
            self.assertEqual(self.calcular(equity, trades=trades),
                             [3.52, 4.40, 4.64, 4.64, 4.64])
        self.assertEqual([(p.lots_open, p.open, p.closes) for p in trades], estado)

    def test_precios_no_cambian_los_suelos(self):
        precios = [Price(D('1.20000'), D('1.20012'))] * 5
        resultado = self.trayectoria.calcular(0, 99, 5, precios, precios,
                                               precios[0], [])
        self.assertEqual(resultado, [-1.12, -0.24, 0, 0, 0])
        self.assertEqual(len(precios), 5)

    def test_compatibilidad_constructor(self):
        self.trayectoria = TrayectoriaFalloPropuesta(
            escalon_user=6.0, gamma=.25, lotes_max=.1,
            range_price=.001, spread=.00012, pip_size=.00001, escenario='f')
        self.assertEqual(self.calcular(0), [-1.12, -0.24, 0, 0, 0])
        self.assertEqual(self.trayectoria.escenario, 'f')
        with self.assertRaises(ValueError):
            TrayectoriaFalloPropuesta(gamma=0)

    def test_precision_y_llamadas_independientes(self):
        resultado = self.calcular(D('1.2345'))
        self.assertEqual(resultado, [.1145, .9945, 1.2345, 1.2345, 1.2345])
        resultado[0] = 999
        self.assertEqual(self.calcular(0), [-1.12, -.24, 0, 0, 0])


if __name__ == '__main__':
    unittest.main()
