import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import common
import market
from back_test.serie_velas_simple import SerieVelasSimple
from common import Candle, Price
from common.candle import Candle as CandleModule
from market import Market
from market.price import Price as MarketPrice


class TestCandle(unittest.TestCase):
    def test_public_imports_share_one_class_and_market_does_not_export_candle(self):
        self.assertIs(Candle, common.Candle)
        self.assertIs(Candle, CandleModule)
        self.assertFalse(hasattr(market, "Candle"))
        self.assertIs(market.Market, Market)

    def test_preserves_bid_ask_timestamp_volume_and_legacy_access(self):
        timestamp = datetime(2026, 12, 18, tzinfo=timezone.utc)
        quotes = (
            MarketPrice(Decimal("1.10000"), Decimal("1.10002")),
            Price(Decimal("1.10003"), Decimal("1.10006")),
            Price(Decimal("1.09998"), Decimal("1.10000")),
            Price(Decimal("1.10001"), Decimal("1.10005")),
        )
        candle = Candle(
            timestamp=timestamp,
            open=quotes[0],
            high=quotes[1],
            low=quotes[2],
            close=quotes[3],
            volume=12.5,
        )

        self.assertIs(candle.timestamp, timestamp)
        for field, quote in zip(("open", "high", "low", "close"), quotes):
            with self.subTest(field=field):
                actual = getattr(candle, field)
                self.assertIs(actual, quote)
                self.assertEqual(actual.bid, quote.bid)
                self.assertEqual(actual.ask, quote.ask)
        self.assertEqual(candle.volume, 12.5)
        self.assertIsInstance(candle.volume, float)

        with self.assertRaises(AttributeError):
            candle.timestamp = timestamp + timedelta(minutes=1)

        duplicate = Candle(timestamp, *quotes, 12.5)
        self.assertNotEqual(candle, duplicate)

    def test_simple_series_builds_common_candles_with_decimal_quotes(self):
        timestamp = datetime(2026, 12, 18, tzinfo=timezone.utc)
        series = SerieVelasSimple(
            p0=Decimal("1.10000"),
            secuencia=[1],
            spread=Decimal("0.00012"),
            step=Decimal("0.00010"),
            t0=timestamp,
            intervalo=5,
        )

        candles = series.velas()

        self.assertEqual(len(candles), 2)
        self.assertTrue(all(type(candle) is Candle for candle in candles))
        self.assertEqual(candles[0].timestamp, timestamp)
        self.assertEqual(candles[0].open.bid, Decimal("1.10000"))
        self.assertEqual(candles[0].close.bid, Decimal("1.10010"))
        self.assertEqual(candles[0].high.ask, Decimal("1.10022"))
        self.assertEqual(candles[0].low.ask, Decimal("1.10012"))
        self.assertEqual(candles[0].volume, 1000.0)
        self.assertEqual(candles[1].timestamp, timestamp + timedelta(minutes=5))


class TestMarketCandleIntegration(unittest.TestCase):
    def test_market_buy_and_sell_partial_then_total_close(self):
        initial = Price(Decimal("1.10000"), Decimal("1.10002"))
        favorable = Price(Decimal("1.10012"), Decimal("1.10014"))

        for side in ("buy", "sell"):
            with self.subTest(side=side):
                market_simulation = Market()
                if side == "buy":
                    position = market_simulation.open_buy(
                        initial, Decimal("1"), datetime(2026, 12, 18)
                    )
                    close_price = favorable
                    realized_close = favorable.bid
                else:
                    position = market_simulation.open_sell(
                        favorable, Decimal("1"), datetime(2026, 12, 18)
                    )
                    close_price = initial
                    realized_close = initial.ask

                self.assertEqual(position.ticket, 1)
                opening_price = initial if side == "buy" else favorable
                self.assertEqual(
                    market_simulation.magnitudes(opening_price).eq,
                    -2.0,
                )

                partial = market_simulation.close_position(
                    position.ticket,
                    close_price,
                    datetime(2026, 12, 18, 0, 1),
                    Decimal("0.4"),
                )
                self.assertEqual(partial.close, realized_close)
                self.assertEqual(position.lots_open, Decimal("0.6"))
                self.assertEqual(market_simulation.bn_acumulado, Decimal("4.0"))
                magnitudes = market_simulation.magnitudes(close_price)
                self.assertEqual(
                    (magnitudes.bn_acumulado, magnitudes.pl, magnitudes.eq),
                    (4.0, 6.0, 10.0),
                )

                market_simulation.close_position(
                    position.ticket,
                    close_price,
                    datetime(2026, 12, 18, 0, 2),
                    Decimal("0.6"),
                )
                self.assertEqual(market_simulation.bn_acumulado, Decimal("10.0"))
                magnitudes = market_simulation.magnitudes(close_price)
                self.assertEqual(
                    (magnitudes.bn_acumulado, magnitudes.pl, magnitudes.eq),
                    (10.0, 0.0, 10.0),
                )
                self.assertEqual(market_simulation.positions_open, [])
                self.assertEqual(market_simulation.positions_closed, [position])


if __name__ == "__main__":
    unittest.main()
