"""Parámetros comunes a cualquier generador de árboles."""

from dataclasses import dataclass
from decimal import Decimal

from common.price import Price


@dataclass(frozen=True)
class DatosGeneracionArbol:
    """Objeto de parámetros base (Parameter Object).

    El precio inicial siempre procede de common.price.Price.
    """

    precio_inicial: Price

    def __post_init__(self) -> None:
        if not isinstance(self.precio_inicial, Price):
            raise TypeError("precio_inicial debe ser common.price.Price.")
        bid, ask = self.precio_inicial.bid, self.precio_inicial.ask
        if not isinstance(bid, Decimal) or not isinstance(ask, Decimal):
            raise TypeError("bid y ask deben ser Decimal.")
        if not bid.is_finite() or not ask.is_finite() or ask <= bid:
            raise ValueError("Precio inicial inválido: se requiere ask > bid y valores finitos.")
