from datetime import datetime
from decimal import Decimal

from market.position import Position, _PIP_SIZE
from market.price import Price


class Buy(Position):
    """
    Posición de compra.
    """

    def __init__(
        self,
        ticket: int,
        open: Price,
        open_time: datetime,
        lots: Decimal,
    ):
        super().__init__(ticket=ticket, open=open.ask, open_time=open_time, lots=lots)

    def close_price(self, price: Price) -> Decimal:
        return price.bid

    def pnl_for_close(self, close_price: Decimal, lots: Decimal) -> Decimal:
        return lots * (close_price - self._open) / _PIP_SIZE

    def pl(self, price: Price) -> Decimal:
        return self.lots_open * (price.bid - self._open) / _PIP_SIZE
