import random
from decimal import Decimal
from typing import List, Optional

from back_test.serie_precios_base import SeriePreciosBase


class SeriePreciosAleatoria(SeriePreciosBase):
    """
    Serie de precios sintética con paseo aleatorio (random walk).

    En cada instante el precio sube o baja un step con probabilidad 50/50.
    La semilla fija garantiza reproducibilidad para depuración.

    Parameters
    ----------
    p0      : Precio bid inicial.
    n       : Número total de precios (incluido P0). Default 100.
    spread  : Spread fijo del instrumento.
    step    : Magnitud del movimiento por instante (default 100 pips).
    semilla : Semilla del generador aleatorio. Default 42.
    """

    def __init__(
        self,
        p0: Decimal = Decimal('1.25000'),
        n: int = 100,
        spread: Decimal = Decimal('0.00012'),
        step: Decimal = Decimal('0.00100'),
        semilla: int = 42,
    ):
        self._spread = spread
        self._step = step
        self._bids = self._generar(p0, n, semilla)

    def _generar(self, p0: Decimal, n: int, semilla: int) -> List[Decimal]:
        rng = random.Random(semilla)
        precios = [p0]
        precio_actual = p0
        for _ in range(n - 1):
            precio_actual = (
                precio_actual + self._step if rng.random() >= 0.5
                else precio_actual - self._step
            )
            precios.append(precio_actual)
        return precios

    @property
    def spread(self) -> Decimal:
        return self._spread

    def precios_bid(self) -> List[Decimal]:
        return list(self._bids)
