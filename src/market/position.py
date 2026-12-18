from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import List

from market.partial_close import PartialClose
from market.price import Price

_PIP_SIZE = Decimal('0.00001')


class Position(ABC):
    """
    Posición abierta en el mercado Forex.
    """

    def __init__(
        self,
        ticket: int,
        open: Decimal,
        open_time: datetime,
        lots: Decimal,
    ):
        self._ticket = ticket
        self._open = open
        self._open_time = open_time
        self._lots = lots
        self._closes: List[PartialClose] = []

    @property
    def ticket(self) -> int:
        return self._ticket

    @property
    def open(self) -> Decimal:
        return self._open

    @property
    def open_time(self) -> datetime:
        return self._open_time

    @property
    def lots(self) -> Decimal:
        return self._lots

    @property
    def closes(self) -> List[PartialClose]:
        return list(self._closes)

    @property
    def lots_open(self) -> Decimal:
        return self._lots - sum((c.lots for c in self._closes), Decimal('0'))

    @property
    def is_closed(self) -> bool:
        return self.lots_open <= Decimal('0')

    def add_close(self, partial_close: PartialClose) -> None:
        if partial_close.lots > self.lots_open:
            raise ValueError(
                f'No se pueden cerrar {partial_close.lots} lotes: '
                f'solo hay {self.lots_open} abiertos.'
            )
        self._closes.append(partial_close)

    def close(self, price: Price, time: datetime, lots: Decimal) -> PartialClose:
        close_value = self.close_price(price)
        partial = PartialClose(close=close_value, close_time=time, lots=lots)
        self.add_close(partial)
        return partial

    @abstractmethod
    def close_price(self, price: Price) -> Decimal:
        """Precio de cierre aplicable a esta posición (bid/ask según tipo)."""
        pass

    @abstractmethod
    def pnl_for_close(self, close_price: Decimal, lots: Decimal) -> Decimal:
        """BN realizado por un cierre parcial/total."""
        pass

    @abstractmethod
    def pl(self, price: Price) -> Decimal:
        pass

    def __repr__(self) -> str:
        return (
            f'{self.__class__.__name__}(ticket={self._ticket}, '
            f'open={self._open}, lots={self._lots}, '
            f'lots_open={self.lots_open})'
        )
