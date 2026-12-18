from datetime import datetime

from .price import Price


class Candle:
    """Vela OHLCV con cotizaciones bid/ask."""

    def __init__(
        self,
        timestamp: datetime,
        open: Price,
        high: Price,
        low: Price,
        close: Price,
        volume: float,
    ):
        self._timestamp = timestamp
        self._open = open
        self._high = high
        self._low = low
        self._close = close
        self._volume = volume

    @property
    def timestamp(self) -> datetime:
        return self._timestamp

    @property
    def open(self) -> Price:
        return self._open

    @property
    def high(self) -> Price:
        return self._high

    @property
    def low(self) -> Price:
        return self._low

    @property
    def close(self) -> Price:
        return self._close

    @property
    def volume(self) -> float:
        return self._volume

    def __repr__(self) -> str:
        return (
            f'Candle(timestamp={self._timestamp}, '
            f'open={self._open.bid}, high={self._high.bid}, '
            f'low={self._low.bid}, close={self._close.bid}, '
            f'volume={self._volume})'
        )
