from abc import ABC, abstractmethod
from typing import List

from market.candle import Candle
from market.price import Price


class PredictorBase(ABC):
    """
    Interfaz abstracta para el predictor de precios del MPC.
    """

    @abstractmethod
    def predecir(
        self,
        historial: List[Candle],
        precio_actual: Price,
        n_horizonte: int,
    ) -> List[Price]:
        """
        Estima los próximos n_horizonte precios de acierto.
        """
        pass
