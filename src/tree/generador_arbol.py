"""Contrato común (Strategy) para los generadores de árboles."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from .arbol import Arbol
from .datos_generacion_arbol import DatosGeneracionArbol

T_Datos = TypeVar("T_Datos", bound=DatosGeneracionArbol)


class GeneradorArbol(ABC, Generic[T_Datos]):
    """Construye un Arbol a partir de un objeto de parámetros.

    Ni el modelo financiero ni ControladorMPC forman parte de este contrato.
    """

    @abstractmethod
    def generar(self, datos: T_Datos) -> Arbol:
        """Generar un árbol independiente de otras ejecuciones."""
