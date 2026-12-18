from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Dict, List

from market.buy import Buy
from market.partial_close import PartialClose
from market.position import Position
from market.price import Price
from market.sell import Sell


@dataclass(frozen=True)
class MagnitudesMarket:
    """
    Snapshot de las magnitudes financieras del Market en un instante.
    """
    pl: float
    bn_acumulado: float
    eq: float


class Market:
    """
    Gestiona las posiciones abiertas y cerradas en el mercado Forex simulado.
    """

    def __init__(self):
        # Índice rápido por ticket (lookup O(1))
        self._positions_by_ticket: Dict[int, Position] = {}

        # Estructuras de recorrido/análisis
        self._positions_open: List[Position] = []
        self._positions_closed: List[Position] = []

        self._bn_acumulado: Decimal = Decimal('0')
        self._counter: int = 0

    # ------------------------------------------------------------------
    # Apertura de posiciones
    # ------------------------------------------------------------------

    def open_buy(self, price: Price, lots: Decimal, time: datetime) -> Buy:
        ticket = self._next_ticket()
        buy = Buy(ticket=ticket, open=price, open_time=time, lots=lots)
        self._positions_by_ticket[ticket] = buy
        self._positions_open.append(buy)
        return buy

    def open_sell(self, price: Price, lots: Decimal, time: datetime) -> Sell:
        ticket = self._next_ticket()
        sell = Sell(ticket=ticket, open=price, open_time=time, lots=lots)
        self._positions_by_ticket[ticket] = sell
        self._positions_open.append(sell)
        return sell

    # ------------------------------------------------------------------
    # Cierre de posiciones
    # ------------------------------------------------------------------

    def close_position(
        self,
        ticket: int,
        price: Price,
        time: datetime,
        lots: Decimal,
    ) -> PartialClose:
        pos = self._positions_by_ticket[ticket]

        partial = pos.close(price=price, time=time, lots=lots)
        bn = pos.pnl_for_close(close_price=partial.close, lots=lots)
        self._bn_acumulado += bn

        # Si queda totalmente cerrada, mover de abiertas a cerradas
        if pos.is_closed:
            del self._positions_by_ticket[ticket]
            self._positions_open.remove(pos)
            self._positions_closed.append(pos)

        return partial

    # ------------------------------------------------------------------
    # Magnitudes financieras
    # ------------------------------------------------------------------

    def magnitudes(self, price: Price) -> MagnitudesMarket:
        pl = float(sum(
            (pos.pl(price) for pos in self._positions_open),
            Decimal('0'),
        ))
        bn = float(self._bn_acumulado)
        return MagnitudesMarket(pl=pl, bn_acumulado=bn, eq=bn + pl)

    def eq_real(self, price: Price) -> Decimal:
        pl = sum(
            (pos.pl(price) for pos in self._positions_open),
            Decimal('0'),
        )
        return self._bn_acumulado + pl

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------

    @property
    def positions_open(self) -> List[Position]:
        return list(self._positions_open)

    @property
    def positions_closed(self) -> List[Position]:
        return list(self._positions_closed)

    @property
    def bn_acumulado(self) -> Decimal:
        return self._bn_acumulado

    # ------------------------------------------------------------------
    # Helpers privados
    # ------------------------------------------------------------------

    def _next_ticket(self) -> int:
        self._counter += 1
        return self._counter
