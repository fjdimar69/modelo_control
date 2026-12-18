from abc import ABC, abstractmethod
from decimal import Decimal
from typing import List

from market.candle import Candle


class SerieVelasBase(ABC):
    """
    Abstracción de una fuente de velas para el backtest.

    Permite intercambiar datos históricos reales, generados
    sintéticamente o cargados desde CSV sin modificar el resto
    del sistema.

    El precio del modelo LP es vela.open.bid en cada instante.
    """

    @property
    @abstractmethod
    def spread(self) -> Decimal:
        """Spread fijo del instrumento."""
        pass

    @abstractmethod
    def velas(self) -> List[Candle]:
        """
        Devuelve la lista completa de velas en orden temporal.
        La primera vela es k=0, la última es k=N-1.
        """
        pass

    def __len__(self) -> int:
        return len(self.velas())
