from decimal import Decimal


class Price:
    """
    Precio bid/ask de un instrumento Forex.

    El ask siempre es mayor que el bid.
    La diferencia ask - bid es el spread.
    """

    def __init__(self, bid: Decimal, ask: Decimal):
        self._bid = bid
        self._ask = ask

    @property
    def bid(self) -> Decimal:
        return self._bid

    @property
    def ask(self) -> Decimal:
        return self._ask

    def __repr__(self) -> str:
        return f'Price(bid={self._bid}, ask={self._ask})'
