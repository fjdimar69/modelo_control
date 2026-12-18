"""Pruebas deterministas del paquete market (MKT-D02 a MKT-D06).

Desde la raíz, en PowerShell:
    $env:PYTHONPATH = 'src'
    .\env311\Scripts\python.exe -B tests\market\test.market.py -v

El punto del nombre impide el descubrimiento estándar de unittest.
No se fijan como contratos las entradas inválidas aún sin validación aprobada.
"""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from common.price import Price as CommonPrice
from market import Buy, Market, PartialClose, Position, Price, Sell
from market.market import MagnitudesMarket


D = Decimal
T0 = datetime(2026, 12, 18, tzinfo=timezone.utc)
T1 = T0 + timedelta(minutes=1)
T2 = T0 + timedelta(minutes=2)


def precio(bid, ask):
    return Price(D(bid), D(ask))


class TestPriceYPartialClose(unittest.TestCase):
    def test_price_conserva_decimales_y_herencia(self):
        quote = precio('1.10000', '1.10002')
        self.assertIsInstance(quote, CommonPrice)
        self.assertEqual(quote.bid, D('1.10000'))
        self.assertEqual(quote.ask, D('1.10002'))
        self.assertEqual(quote.ask - quote.bid, D('0.00002'))
        self.assertIsInstance(quote.bid, Decimal)
        self.assertIsInstance(quote.ask, Decimal)

    def test_propiedades_publicas_sin_setter(self):
        quote = precio('1.10000', '1.10002')
        partial = PartialClose(D('1.10012'), T1, D('0.4'))
        for obj, field, value in (
            (quote, 'bid', D('1')), (quote, 'ask', D('2')),
            (partial, 'close', D('1')), (partial, 'close_time', T2),
            (partial, 'lots', D('1')),
        ):
            with self.subTest(field=field):
                with self.assertRaises(AttributeError):
                    setattr(obj, field, value)

    def test_partial_close_conserva_campos(self):
        partial = PartialClose(D('1.10012'), T1, D('0.4'))
        self.assertEqual(partial.close, D('1.10012'))
        self.assertEqual(partial.close_time, T1)
        self.assertEqual(partial.lots, D('0.4'))


class TestPosiciones(unittest.TestCase):
    def setUp(self):
        self.initial = precio('1.10000', '1.10002')

    def test_position_es_abstracta(self):
        with self.assertRaises(TypeError):
            Position(1, D('1.10000'), T0, D('1'))

    def test_apertura_y_spread_buy_sell(self):
        for cls, opening in ((Buy, '1.10002'), (Sell, '1.10000')):
            with self.subTest(side=cls.__name__):
                pos = cls(7, self.initial, T0, D('2'))
                self.assertIsInstance(pos, Position)
                self.assertEqual(pos.ticket, 7)
                self.assertEqual(pos.open, D(opening))
                self.assertEqual(pos.open_time, T0)
                self.assertEqual(pos.lots, D('2'))
                self.assertEqual(pos.lots_open, D('2'))
                self.assertFalse(pos.is_closed)
                self.assertEqual(pos.closes, [])
                self.assertEqual(pos.pl(self.initial), D('-4'))

    def test_signos_y_escala_de_pl_y_pnl(self):
        # Resultados manuales con incremento de precio 0.00001 y dos lotes.
        cases = (
            (Buy, '1.10012', '1.10014', '1.10012', '20'),
            (Buy, '1.09992', '1.09994', '1.09992', '-20'),
            (Sell, '1.09988', '1.09990', '1.09990', '20'),
            (Sell, '1.10008', '1.10010', '1.10010', '-20'),
            (Buy, '1.10002', '1.10004', '1.10002', '0'),
            (Sell, '1.09998', '1.10000', '1.10000', '0'),
        )
        for cls, bid, ask, closing, expected in cases:
            with self.subTest(side=cls.__name__, expected=expected):
                pos = cls(1, self.initial, T0, D('2'))
                quote = precio(bid, ask)
                self.assertEqual(pos.close_price(quote), D(closing))
                self.assertEqual(pos.pl(quote), D(expected))
                self.assertEqual(pos.pnl_for_close(D(closing), D('2')), D(expected))

    def test_cierre_directo_parcial_y_total(self):
        for cls, quote, closing in (
            (Buy, precio('1.10012', '1.10014'), '1.10012'),
            (Sell, precio('1.09988', '1.09990'), '1.09990'),
        ):
            with self.subTest(side=cls.__name__):
                pos = cls(1, self.initial, T0, D('1'))
                partial = pos.close(quote, T1, D('0.4'))
                self.assertIsInstance(partial, PartialClose)
                self.assertEqual(partial.close, D(closing))
                self.assertEqual(partial.close_time, T1)
                self.assertEqual(partial.lots, D('0.4'))
                self.assertIs(pos.closes[0], partial)
                self.assertEqual(pos.lots, D('1'))
                self.assertEqual(pos.lots_open, D('0.6'))
                self.assertFalse(pos.is_closed)
                self.assertEqual(pos.pl(quote), D('6'))
                pos.close(quote, T2, D('0.6'))
                self.assertTrue(pos.is_closed)
                self.assertEqual(pos.lots_open, D('0'))
                self.assertEqual(pos.pl(quote), D('0'))
                self.assertEqual(len(pos.closes), 2)

    def test_add_close_y_copia_superficial_de_cierres(self):
        pos = Buy(1, self.initial, T0, D('1'))
        partial = PartialClose(D('1.10012'), T1, D('0.4'))
        pos.add_close(partial)
        copy = pos.closes
        self.assertIs(copy[0], partial)
        copy.clear()
        self.assertEqual(pos.closes, [partial])
        self.assertEqual(pos.lots_open, D('0.6'))


class TestMarket(unittest.TestCase):
    def setUp(self):
        self.market = Market()
        self.initial = precio('1.10000', '1.10002')
        self.up = precio('1.10012', '1.10014')

    def assert_magnitudes(self, quote, bn, pl, eq):
        snapshot = self.market.magnitudes(quote)
        self.assertIsInstance(snapshot, MagnitudesMarket)
        for field, expected in (('bn_acumulado', bn), ('pl', pl), ('eq', eq)):
            value = getattr(snapshot, field)
            self.assertIsInstance(value, float)
            self.assertAlmostEqual(value, float(expected), places=12)
        self.assertIsInstance(self.market.bn_acumulado, Decimal)
        self.assertIsInstance(self.market.eq_real(quote), Decimal)
        self.assertEqual(self.market.bn_acumulado, D(bn))
        self.assertEqual(self.market.eq_real(quote), D(eq))

    def test_estado_inicial(self):
        self.assertEqual(self.market.positions_open, [])
        self.assertEqual(self.market.positions_closed, [])
        self.assert_magnitudes(self.initial, '0', '0', '0')

    def test_tickets_consecutivos_sin_reutilizacion(self):
        buy = self.market.open_buy(self.initial, D('1'), T0)
        sell = self.market.open_sell(self.initial, D('2'), T0)
        self.assertIsInstance(buy, Buy)
        self.assertIsInstance(sell, Sell)
        self.assertEqual((buy.ticket, sell.ticket), (1, 2))
        self.assertEqual(self.market.positions_open, [buy, sell])
        self.market.close_position(buy.ticket, self.up, T1, D('1'))
        third = self.market.open_buy(self.initial, D('1'), T2)
        self.assertEqual(third.ticket, 3)
        self.assertEqual(self.market.positions_open, [sell, third])
        self.assertEqual(self.market.positions_closed, [buy])
        other = Market().open_buy(self.initial, D('1'), T0)
        self.assertEqual(other.ticket, 1)

    def test_cierres_parciales_a_precios_distintos_y_conciliacion(self):
        for side, final_quote in (
            ('buy', precio('1.09992', '1.09994')),
            ('sell', precio('1.10020', '1.10022')),
        ):
            with self.subTest(side=side):
                self.market = Market()
                opening = self.initial if side == 'buy' else self.up
                closing = self.up if side == 'buy' else self.initial
                pos = getattr(self.market, 'open_' + side)(opening, D('1'), T0)
                self.assert_magnitudes(opening, '0', '-2', '-2')
                before = self.market.eq_real(closing)
                partial = self.market.close_position(pos.ticket, closing, T1, D('0.4'))
                self.assertIs(pos.closes[0], partial)
                self.assertEqual(partial.close_time, T1)
                self.assertEqual(partial.lots, D('0.4'))
                self.assertEqual(partial.close, closing.bid if side == 'buy' else closing.ask)
                self.assertEqual(pos.lots_open, D('0.6'))
                self.assertEqual(self.market.positions_open, [pos])
                self.assertEqual(self.market.positions_closed, [])
                self.assert_magnitudes(closing, '4', '6', '10')
                self.assertEqual(self.market.eq_real(closing), before)
                self.assert_magnitudes(final_quote, '4', '-6', '-2')
                self.market.close_position(pos.ticket, final_quote, T2, D('0.6'))
                self.assert_magnitudes(final_quote, '-2', '0', '-2')
                self.assertTrue(pos.is_closed)
                self.assertEqual(self.market.positions_open, [])
                self.assertEqual(self.market.positions_closed, [pos])
                self.assertEqual(len(pos.closes), 2)

    def test_agregacion_buy_sell_con_distintos_lotes(self):
        buy = self.market.open_buy(self.initial, D('2'), T0)
        sell = self.market.open_sell(self.initial, D('0.5'), T0)
        # BUY: +20; SELL: -7. Al cerrar un lote BUY: BN=10, PL=3.
        self.assert_magnitudes(self.up, '0', '13', '13')
        self.market.close_position(buy.ticket, self.up, T1, D('1'))
        self.assert_magnitudes(self.up, '10', '3', '13')
        self.market.close_position(sell.ticket, self.up, T1, D('0.5'))
        self.assert_magnitudes(self.up, '3', '10', '13')
        self.market.close_position(buy.ticket, self.up, T2, D('1'))
        self.assert_magnitudes(self.up, '13', '0', '13')
        self.assertEqual(self.market.positions_closed, [sell, buy])

    def test_cierre_excesivo_no_modifica_estado_y_permite_recuperacion(self):
        for side in ('buy', 'sell'):
            with self.subTest(side=side):
                self.market = Market()
                pos = getattr(self.market, 'open_' + side)(self.initial, D('1'), T0)
                self.market.close_position(pos.ticket, self.up, T1, D('0.4'))
                previous = self.market.magnitudes(self.up)
                closes = pos.closes
                with self.assertRaises(ValueError):
                    self.market.close_position(pos.ticket, self.up, T2, D('0.7'))
                self.assertEqual(pos.closes, closes)
                self.assertEqual(pos.lots_open, D('0.6'))
                self.assertEqual(self.market.magnitudes(self.up), previous)
                self.assertEqual(self.market.positions_open, [pos])
                self.assertEqual(self.market.positions_closed, [])
                self.market.close_position(pos.ticket, self.up, T2, D('0.6'))
                self.assertTrue(pos.is_closed)
                self.assertEqual(self.market.positions_closed, [pos])

    def test_ticket_inexistente_no_modifica_estado(self):
        pos = self.market.open_buy(self.initial, D('1'), T0)
        before = self.market.magnitudes(self.up)
        with self.assertRaises(KeyError):
            self.market.close_position(999, self.up, T1, D('1'))
        self.assertEqual(self.market.magnitudes(self.up), before)
        self.assertEqual(pos.closes, [])
        self.assertEqual(self.market.positions_open, [pos])
        self.assertEqual(self.market.positions_closed, [])

    def test_ticket_cerrado_no_contabiliza_dos_veces(self):
        pos = self.market.open_buy(self.initial, D('1'), T0)
        self.market.close_position(pos.ticket, self.up, T1, D('1'))
        with self.assertRaises(KeyError):
            self.market.close_position(pos.ticket, self.up, T2, D('1'))
        self.assert_magnitudes(self.up, '10', '0', '10')
        self.assertEqual(len(pos.closes), 1)
        self.assertEqual(self.market.positions_closed, [pos])

    def test_listas_de_posiciones_son_copias_superficiales(self):
        pos = self.market.open_buy(self.initial, D('1'), T0)
        opened = self.market.positions_open
        self.assertIs(opened[0], pos)
        opened.clear()
        self.assertEqual(self.market.positions_open, [pos])
        self.market.close_position(pos.ticket, self.up, T1, D('1'))
        closed = self.market.positions_closed
        self.assertIs(closed[0], pos)
        closed.clear()
        self.assertEqual(self.market.positions_closed, [pos])

    def test_snapshot_inmutable_e_independiente_del_estado_posterior(self):
        pos = self.market.open_buy(self.initial, D('1'), T0)
        snapshot = self.market.magnitudes(self.up)
        with self.assertRaises(FrozenInstanceError):
            snapshot.eq = 0.0
        self.market.close_position(pos.ticket, self.up, T1, D('1'))
        self.assertEqual(snapshot, MagnitudesMarket(pl=10.0, bn_acumulado=0.0, eq=10.0))
        self.assert_magnitudes(self.up, '10', '0', '10')

    def test_common_price_es_compatible(self):
        quote = CommonPrice(D('1.10000'), D('1.10002'))
        pos = self.market.open_buy(quote, D('1'), T0)
        self.assertEqual(pos.open, D('1.10002'))
        self.assert_magnitudes(quote, '0', '-2', '-2')
        self.market.close_position(pos.ticket, quote, T1, D('1'))
        self.assert_magnitudes(quote, '-2', '0', '-2')


if __name__ == '__main__':
    unittest.main(verbosity=2)
