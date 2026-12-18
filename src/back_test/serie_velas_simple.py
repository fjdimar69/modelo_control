from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from back_test.serie_velas_base import SerieVelasBase
from market.candle import Candle
from market.price import Price


class SerieVelasSimple(SerieVelasBase):
    """
    Serie de velas sintética generada a partir de una secuencia
    de movimientos (1=sube, 0=baja).

    Genera velas OHLCV donde:
    - open  = precio bid del instante actual.
    - close = precio bid del instante siguiente.
    - high  = max(open.bid, close.bid).
    - low   = min(open.bid, close.bid).
    - ask   = bid + spread en todos los precios.
    - volume= 1000.0 (constante, sin uso actual).

    La última vela tiene close = open (no hay instante siguiente).

    Parameters
    ----------
    p0        : Precio bid inicial.
    secuencia : Lista de movimientos (1=sube, 0=baja).
                None → zigzag [1, 0] repetido para 99 movimientos.
    spread    : Spread fijo del instrumento.
    step      : Magnitud del movimiento por instante (default 100 pips).
    t0        : Timestamp de la primera vela. Default 2024-01-02 08:00:00.
    intervalo : Duración de cada vela en minutos. Default 60 min.
    """

    _SECUENCIA_DEFAULT: List[int] = [1, 0] * 49 + [1]

    def __init__(
        self,
        p0: Decimal = Decimal('1.25000'),
        secuencia: Optional[List[int]] = None,
        spread: Decimal = Decimal('0.00012'),
        step: Decimal = Decimal('0.00100'),
        t0: datetime = datetime(2024, 1, 2, 8, 0, 0),
        intervalo: int = 60,
    ):
        self._spread = spread
        self._step = step
        self._velas = self._generar(
            p0, secuencia or self._SECUENCIA_DEFAULT, t0, intervalo,
        )

    def _generar(
        self,
        p0: Decimal,
        secuencia: List[int],
        t0: datetime,
        intervalo: int,
    ) -> List[Candle]:
        # Generar lista de N+1 bids → N velas
        bids = [p0]
        bid_actual = p0
        for mov in secuencia:
            bid_actual = (
                bid_actual + self._step if mov == 1
                else bid_actual - self._step
            )
            bids.append(bid_actual)

        return self._bids_a_velas(bids, t0, intervalo)

    def _bids_a_velas(
        self,
        bids: List[Decimal],
        t0: datetime,
        intervalo: int,
    ) -> List[Candle]:
        velas = []
        for i in range(len(bids) - 1):
            open_bid  = bids[i]
            close_bid = bids[i + 1]
            high_bid  = max(open_bid, close_bid)
            low_bid   = min(open_bid, close_bid)
            ts = t0 + timedelta(minutes=intervalo * i)
            velas.append(self._crear_vela(ts, open_bid, high_bid, low_bid, close_bid))

        # Última vela: close = open (no hay instante siguiente)
        ts = t0 + timedelta(minutes=intervalo * (len(bids) - 1))
        last_bid = bids[-1]
        velas.append(self._crear_vela(ts, last_bid, last_bid, last_bid, last_bid))

        return velas

    def _crear_vela(
        self,
        ts: datetime,
        open_bid: Decimal,
        high_bid: Decimal,
        low_bid: Decimal,
        close_bid: Decimal,
    ) -> Candle:
        return Candle(
            timestamp=ts,
            open=Price(bid=open_bid,   ask=open_bid  + self._spread),
            high=Price(bid=high_bid,   ask=high_bid  + self._spread),
            low=Price(bid=low_bid,     ask=low_bid   + self._spread),
            close=Price(bid=close_bid, ask=close_bid + self._spread),
            volume=1000.0,
        )

    @property
    def spread(self) -> Decimal:
        return self._spread

    def velas(self) -> List[Candle]:
        return list(self._velas)
