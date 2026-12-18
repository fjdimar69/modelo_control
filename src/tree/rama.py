"""Transición dirigida entre dos nodos del árbol."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional


@dataclass(frozen=True, slots=True)
class Rama:
    """Transición origen -> destino.

    `probabilidad_condicional` es P(destino | origen), no la probabilidad
    incondicional de un circuito. Es opcional: aciertos/fallos puede omitirla.
    """

    origen: str
    destino: str
    etiqueta: str = ""
    probabilidad_condicional: Optional[Decimal] = None

    def __post_init__(self) -> None:
        if not self.origen or not self.destino:
            raise ValueError("Origen y destino deben estar identificados.")
        if self.origen == self.destino:
            raise ValueError("Una rama no puede conectar un nodo consigo mismo.")
        if self.probabilidad_condicional is not None:
            try:
                p = Decimal(str(self.probabilidad_condicional))
            except (ValueError, InvalidOperation) as exc:
                raise ValueError("Probabilidad condicional inválida.") from exc
            if not p.is_finite() or not (Decimal(0) <= p <= Decimal(1)):
                raise ValueError("La probabilidad condicional debe estar entre 0 y 1.")
            object.__setattr__(self, "probabilidad_condicional", p)
