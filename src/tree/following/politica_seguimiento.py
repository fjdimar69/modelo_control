"""Contrato Strategy para decidir cuándo reoptimizar después de avanzar."""

from abc import ABC, abstractmethod

from tree.arbol import Arbol
from tree.nodo import Nodo
from tree.rama import Rama


class PoliticaSeguimiento(ABC):
    """La política interpreta el paso; nunca llama al solver ni al Market."""

    @abstractmethod
    def requiere_reoptimizacion(self, arbol: Arbol, rama: Rama, nodo: Nodo) -> bool:
        """Devolver True si corresponde reconstruir y resolver otro modelo."""
