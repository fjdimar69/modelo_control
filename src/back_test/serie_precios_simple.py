from decimal import Decimal
from typing import List, Optional

from back_test.serie_precios_base import SeriePreciosBase


class SeriePreciosSimple(SeriePreciosBase):
    """
    Serie de precios sintética generada a partir de una secuencia
    de movimientos (1=sube, 0=baja).

    Por defecto genera 100 precios en zigzag desde P0=1.25000
    con paso de 100 pips.

    Parameters
    ----------
    p0       : Precio bid inicial.
    secuencia: Lista de movimientos (1=sube, 0=baja). Si es None,
               se usa zigzag [1, 0] repetido para 99 movimientos.
    spread   : Spread fijo del instrumento.
    step     : Magnitud del movimiento por instante (default 100 pips).
    """

    _SECUENCIA_DEFAULT: List[int] = [1, 0] * 49 + [1]  # 99 movimientos -> 100 precios

    def __init__(
        self,
        p0: Decimal = Decimal('1.25000'),
        secuencia: Optional[List[int]] = None,
        spread: Decimal = Decimal('0.00012'),
        step: Decimal = Decimal('0.00100'),
    ):
        self._spread = spread
        self._step = step
        self._bids = self._generar(p0, secuencia or self._SECUENCIA_DEFAULT)

    def _generar(self, p0: Decimal, secuencia: List[int]) -> List[Decimal]:
        precios = [p0]
        precio_actual = p0
        for mov in secuencia:
            precio_actual = (
                precio_actual + self._step if mov == 1
                else precio_actual - self._step
            )
            precios.append(precio_actual)
        return precios

    @property
    def spread(self) -> Decimal:
        return self._spread

    def precios_bid(self) -> List[Decimal]:
        return list(self._bids)
