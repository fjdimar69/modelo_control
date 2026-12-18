from datetime import datetime
from decimal import Decimal


class PartialClose:
    """
    Cierre parcial o total de una posición.

    Attributes
    ----------
    close      : Precio de cierre (bid para Buy, ask para Sell).
    close_time : Momento del cierre.
    lots       : Lotes cerrados en este cierre.
    """

    def __init__(self, close: Decimal, close_time: datetime, lots: Decimal):
        self._close = close
        self._close_time = close_time
        self._lots = lots

    @property
    def close(self) -> Decimal:
        return self._close

    @property
    def close_time(self) -> datetime:
        return self._close_time

    @property
    def lots(self) -> Decimal:
        return self._lots

    def __repr__(self) -> str:
        return (
            f'PartialClose(close={self._close}, '
            f'close_time={self._close_time}, lots={self._lots})'
        )
