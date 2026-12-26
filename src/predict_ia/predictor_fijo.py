"""Predictor relativo sin estado, exclusivamente para depuración (SPEC-011A)."""

from collections.abc import Sequence
from decimal import Decimal

from market.price import Price
from .predictor_base import PredictorBase


class PredictorFijo(PredictorBase):
    """Repite un patrón SUBE/BAJA desde el bid actual, sin consultar historial.

    R y spread son Decimal positivos en precio. El patrón tiene exactamente
    N componentes; no incluye k=0, no se repite ni se recorta para ajustarlo.
    """

    def __init__(self, patron: Sequence[str], R: Decimal, spread: Decimal):
        if isinstance(patron, (str, bytes)) or not isinstance(patron, Sequence):
            raise TypeError('patron debe ser una secuencia de SUBE/BAJA.')
        if not patron or any(d not in ('SUBE', 'BAJA') for d in patron):
            raise ValueError('patron debe contener movimientos SUBE/BAJA.')
        self._positivo('R', R)
        self._positivo('spread', spread)
        self._patron = tuple(patron)
        self._R = R
        self._spread = spread

    @staticmethod
    def _positivo(nombre, valor):
        if not isinstance(valor, Decimal):
            raise TypeError(f'{nombre} debe ser Decimal, en unidades de precio.')
        if not valor.is_finite() or valor <= 0:
            raise ValueError(f'{nombre} debe ser finito y positivo.')

    def predecir(self, historial, precio_actual: Price, n_horizonte: int) -> list[Price]:
        if isinstance(n_horizonte, bool) or not isinstance(n_horizonte, int):
            raise TypeError('n_horizonte debe ser entero positivo.')
        if n_horizonte < 1 or n_horizonte != len(self._patron):
            raise ValueError('El horizonte debe coincidir con la longitud del patrón.')
        self._positivo('bid', precio_actual.bid)
        self._positivo('ask', precio_actual.ask)
        if precio_actual.ask <= precio_actual.bid:
            raise ValueError('El ask debe ser mayor que el bid.')
        bid = precio_actual.bid
        precios = []
        for direccion in self._patron:
            bid += self._R if direccion == 'SUBE' else -self._R
            self._positivo('bid predicho', bid)
            ask = bid + self._spread
            self._positivo('ask predicho', ask)
            if ask <= bid:
                raise ValueError('El spread debe ser representable en el precio predicho.')
            precios.append(Price(bid, ask))
        return precios
