from abc import ABC, abstractmethod
from decimal import Decimal
from typing import List


class SeriePreciosBase(ABC):
    """
    Abstracción de una fuente de precios para el backtest.

    Permite intercambiar datos históricos reales, generados
    sintéticamente o cargados desde CSV sin modificar el resto
    del sistema.
    """

    @property
    @abstractmethod
    def spread(self) -> Decimal:
        """Spread fijo del instrumento."""
        pass

    @abstractmethod
    def precios_bid(self) -> List[Decimal]:
        """
        Devuelve la lista completa de precios bid en orden temporal.
        El primer elemento es P0, el último es P(N-1).
        """
        pass

    def __len__(self) -> int:
        return len(self.precios_bid())
