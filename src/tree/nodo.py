"""Estado de decisión de un árbol; su cotización usa common.price.Price."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from common.price import Price


@dataclass(frozen=True, slots=True)
class Nodo:
    """Nodo de información identificado por una historia única.

    Dos nodos pueden compartir nombre_precio y cotización (ej. P22), pero
    tener distinto ``id`` al representar historias diferentes.

    ``precio`` debe ser un ``Price`` del proyecto, o ``None`` cuando aún
    no se conoce la cotización (por ejemplo, al construir solo la topología).
    """

    id: str
    instante: int
    nombre_precio: str
    precio: Optional[Price] = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("El id del nodo debe ser un texto no vacío.")
        if not isinstance(self.instante, int) or isinstance(self.instante, bool) or self.instante < 0:
            raise ValueError("El instante del nodo debe ser un entero >= 0.")
        if not isinstance(self.nombre_precio, str) or not self.nombre_precio.strip():
            raise ValueError("El nombre del precio debe ser un texto no vacío.")
        if self.precio is not None and not isinstance(self.precio, Price):
            raise TypeError("El precio del nodo debe ser common.price.Price o None.")
