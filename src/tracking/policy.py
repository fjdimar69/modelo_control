"""API Strategy temporal. No contiene modos funcionales de 012B/C/D."""

from abc import ABC, abstractmethod

from tracking.contracts import TrackingContext, TrackingDecision


class TrackingPolicy(ABC):
    @property
    @abstractmethod
    def requiere_clasificacion(self) -> bool:
        """True si los precios deben pertenecer al plan que se está siguiendo."""
        raise NotImplementedError

    @abstractmethod
    def decidir(self, contexto: TrackingContext) -> TrackingDecision:
        """Consultar datos inmutables y devolver una sola decisión explícita."""
        raise NotImplementedError
