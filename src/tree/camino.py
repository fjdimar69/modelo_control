"""Camino ordenado del árbol, desde la raíz hasta un nodo."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Tuple

from .nodo import Nodo
from .rama import Rama


@dataclass(frozen=True, slots=True)
class Camino:
    """Secuencia de nodos y ramas; no representa una operación financiera."""

    nodos: Tuple[Nodo, ...]
    ramas: Tuple[Rama, ...]

    def __post_init__(self) -> None:
        if not self.nodos:
            raise ValueError("Un camino debe contener al menos un nodo.")
        if len(self.ramas) != len(self.nodos) - 1:
            raise ValueError("El número de ramas debe ser el de nodos menos uno.")
        for a, rama, b in zip(self.nodos, self.ramas, self.nodos[1:]):
            if rama.origen != a.id or rama.destino != b.id:
                raise ValueError("Las ramas no coinciden con la secuencia de nodos.")

    @property
    def ids(self) -> Tuple[str, ...]:
        return tuple(nodo.id for nodo in self.nodos)

    @property
    def origen(self) -> Nodo:
        return self.nodos[0]

    @property
    def destino(self) -> Nodo:
        return self.nodos[-1]

    @property
    def probabilidad(self) -> Optional[Decimal]:
        """Producto de probabilidades condicionales, o None si falta alguna."""
        p = Decimal(1)
        for rama in self.ramas:
            if rama.probabilidad_condicional is None:
                return None
            p *= rama.probabilidad_condicional
        return p
