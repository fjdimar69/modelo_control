"""Resultado inmutable de una observación del mercado en el árbol."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from tree.nodo import Nodo
from tree.rama import Rama
from .estado_seguimiento import EstadoSeguimiento


@dataclass(frozen=True, slots=True)
class ResultadoSeguimiento:
    """Resultado devuelto al controlador, sin ejecutar operaciones.

    En DESVIACION, nodo_actual es el último nodo *válido* y rama es None.
    La orden de reconstruir/optimizar es informativa: la ejecuta el controlador.
    """

    nodo_anterior: Optional[Nodo]
    nodo_actual: Nodo
    rama: Optional[Rama]
    estado: EstadoSeguimiento
    requiere_reoptimizacion: bool
