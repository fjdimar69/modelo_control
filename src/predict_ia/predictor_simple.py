from decimal import Decimal
from typing import List

import numpy as np

from market.candle import Candle
from market.price import Price
from .predictor_base import PredictorBase


class PredictorSimple(PredictorBase):
    """
    Predictor determinista basado en regresión lineal sobre el historial.

    Solo estima los precios de acierto. Los precios de fallo
    son responsabilidad del ControladorMPC.

    Algoritmo
    ---------
    1. Ajusta una recta a los precios close.bid de las últimas N velas.
    2. Extrae la dirección de la pendiente (+1 alcista, -1 bajista).
    3. Genera n_horizonte precios de acierto:
       P(k,a) = P(k-1,a) + step * dirección   k=1..N

    Parameters
    ----------
    spread : Spread del instrumento para calcular el ask de cada Price.
    step   : Movimiento fijo por instante (default 100 pips).
    """

    def __init__(
        self,
        spread: Decimal,
        step: Decimal = Decimal('0.00100'),
    ):
        self._spread = spread
        self._step = step

    def predecir(
        self,
        historial: List[Candle],
        precio_actual: Price,
        n_horizonte: int,
    ) -> List[Price]:
        """
        Estima los precios de acierto k=1..N.

        Returns
        -------
        Lista de n_horizonte Price — precios de acierto.
        """
        direccion = self._calcular_direccion(historial)
        step_dec = Decimal(str(float(self._step)))

        precios_acierto = []
        bid_prev = precio_actual.bid

        for _ in range(n_horizonte):
            bid_a = bid_prev + direccion * step_dec
            precios_acierto.append(Price(bid=bid_a, ask=bid_a + self._spread))
            bid_prev = bid_a

        return precios_acierto

    @staticmethod
    def _calcular_direccion(historial: List[Candle]) -> Decimal:
        """
        Devuelve Decimal('1') si la tendencia es alcista, Decimal('-1') si bajista.
        Usa los precios close.bid de las velas del historial.
        Con menos de 2 velas o pendiente nula, asume alcista por defecto.
        """
        if len(historial) < 2:
            return Decimal('1')
        y = np.array([float(c.close.bid) for c in historial])
        x = np.arange(len(y))
        slope = np.polyfit(x, y, 1)[0]
        return Decimal('1') if slope >= 0 else Decimal('-1')
