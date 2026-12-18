from datetime import datetime
from decimal import Decimal

from market.position import Position, _PIP_SIZE
from market.price import Price


class Sell(Position):
    """
    Posición de venta.
    """

    def __init__(
        self,
        ticket: int,
        open: Price,
        open_time: datetime,
        lots: Decimal,
    ):
        super().__init__(ticket=ticket, open=open.bid, open_time=open_time, lots=lots)

    def close_price(self, price: Price) -> Decimal:
        return price.ask

    def pnl_for_close(self, close_price: Decimal, lots: Decimal) -> Decimal:
        return lots * (self._open - close_price) / _PIP_SIZE

    def pl(self, price: Price) -> Decimal:
        return self.lots_open * (self._open - price.ask) / _PIP_SIZE
