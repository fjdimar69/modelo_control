"""Entrada especializada del generador de aciertos y fallos."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Tuple

from .datos_generacion_arbol import DatosGeneracionArbol
from common.price import Price


@dataclass(frozen=True)
class DatosAciertosFallos(DatosGeneracionArbol):
    """Precio inicial y precios de acierto para k=1..N.

    La lista se transforma en tupla para impedir modificaciones posteriores
    del contenedor. Cada elemento conserva la instancia Price original.
    """

    precios_acierto: Tuple[Price, ...]

    def __post_init__(self) -> None:
        super().__post_init__()
        precios = tuple(self.precios_acierto)
        if not precios:
            raise ValueError("Debe indicarse al menos un precio de acierto.")
        for k, precio in enumerate(precios, start=1):
            if not isinstance(precio, Price):
                raise TypeError(f"El precio de acierto {k} debe ser Price.")
            if (not isinstance(precio.bid, Decimal)
                    or not isinstance(precio.ask, Decimal)):
                raise TypeError(f"El precio de acierto {k} debe usar Decimal.")
            if (not precio.bid.is_finite() or not precio.ask.is_finite()
                    or precio.ask <= precio.bid):
                raise ValueError(f"El precio de acierto {k} es inválido.")
        object.__setattr__(self, "precios_acierto", precios)
