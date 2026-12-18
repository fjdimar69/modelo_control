"""Adaptador que desacopla ControladorMPC de parámetros y generadores."""

from typing import Callable, Generic, TypeVar

from .arbol import Arbol
from .datos_generacion_arbol import DatosGeneracionArbol
from .generador_arbol import GeneradorArbol

T_Contexto = TypeVar("T_Contexto")
T_Datos = TypeVar("T_Datos", bound=DatosGeneracionArbol)


class ServicioGeneracionArbol(Generic[T_Contexto, T_Datos]):
    """Une un generador (Strategy) y un configurador (Dependency Injection).

    ControladorMPC entrega su estado/contexto y solo recibe un Arbol:
        arbol = servicio.generar(estado_controlador)
    El configurador conoce las entradas concretas de cada generador; el
    controlador no tiene por qué conocer DatosMultitrip o DatosAciertosFallos.
    """

    def __init__(
        self,
        generador: GeneradorArbol[T_Datos],
        configurador: Callable[[T_Contexto], T_Datos],
    ) -> None:
        self._generador = generador
        self._configurador = configurador

    def generar(self, contexto: T_Contexto) -> Arbol:
        datos = self._configurador(contexto)
        return self._generador.generar(datos)
