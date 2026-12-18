"""Entrada especializada del generador Multitrip."""

from dataclasses import dataclass
from decimal import Decimal

from .datos_generacion_arbol import DatosGeneracionArbol


@dataclass(frozen=True)
class DatosMultitrip(DatosGeneracionArbol):
    """El horizonte es el número de movimientos FUTUROS.

    Horizonte=2 produce k=0,1,2: tres instantes y cuatro circuitos.
    El incremento se aplica a bid y ask con signos + y -.
    """

    horizonte: int
    incremento: Decimal

    def __post_init__(self) -> None:
        super().__post_init__()
        if (not isinstance(self.horizonte, int)
                or isinstance(self.horizonte, bool) or self.horizonte < 1):
            raise ValueError("horizonte debe ser un entero >= 1.")
        if not isinstance(self.incremento, Decimal):
            raise TypeError("incremento debe ser Decimal, no float.")
        if not self.incremento.is_finite() or self.incremento <= 0:
            raise ValueError("incremento debe ser positivo y finito.")
