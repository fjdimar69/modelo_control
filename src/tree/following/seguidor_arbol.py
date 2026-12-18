"""Seguimiento estructural de una historia a través de un árbol existente."""

from __future__ import annotations

from typing import Optional

from common.price import Price
from tree.arbol import Arbol
from tree.camino import Camino
from tree.nodo import Nodo

from .comparador_precios import ComparadorPrecios
from .estado_seguimiento import EstadoSeguimiento
from .politica_seguimiento import PoliticaSeguimiento
from .resultado_seguimiento import ResultadoSeguimiento


class SeguidorArbol:
    """Identifica el hijo alcanzado usando solo los sucesores del estado actual.

    Distingue historias con la misma cotización (por ejemplo S22_C1 y
    S22_C2). No predice, crea árboles, llama al solver ni ejecuta órdenes.

    Tras TERMINADO o DESVIACION es necesario iniciar una sesión nueva.
    Una petición de reoptimización en estado EN_CURSO es una *señal*;
    no cancela automáticamente el recorrido actual.
    """

    def __init__(
        self,
        politica: PoliticaSeguimiento,
        comparador: Optional[ComparadorPrecios] = None,
    ) -> None:
        if not isinstance(politica, PoliticaSeguimiento):
            raise TypeError("politica debe implementar PoliticaSeguimiento.")
        if comparador is not None and not isinstance(comparador, ComparadorPrecios):
            raise TypeError("comparador debe ser ComparadorPrecios o None.")
        self._politica = politica
        self._comparador = comparador if comparador is not None else ComparadorPrecios()
        self._arbol: Optional[Arbol] = None
        self._nodo: Optional[Nodo] = None
        self._estado = EstadoSeguimiento.NO_INICIADO

    @property
    def estado(self) -> EstadoSeguimiento:
        return self._estado

    @property
    def nodo_actual(self) -> Optional[Nodo]:
        return self._nodo

    @property
    def camino_recorrido(self) -> Optional[Camino]:
        if self._arbol is None or self._nodo is None:
            return None
        return self._arbol.camino_hasta(self._nodo.id)

    def iniciar(self, arbol: Arbol) -> ResultadoSeguimiento:
        """Comenzar o reiniciar una sesión de seguimiento en la raíz."""
        if not isinstance(arbol, Arbol):
            raise TypeError("arbol debe ser tree.arbol.Arbol.")
        arbol.validar()
        if arbol.raiz.precio is None:
            raise ValueError("La raíz debe tener un precio para iniciar el seguimiento.")
        self._arbol = arbol
        self._nodo = arbol.raiz
        if not arbol.hijos(self._nodo.id):
            self._estado = EstadoSeguimiento.TERMINADO
        else:
            self._estado = EstadoSeguimiento.INICIAL
        return ResultadoSeguimiento(
            nodo_anterior=None,
            nodo_actual=self._nodo,
            rama=None,
            estado=self._estado,
            requiere_reoptimizacion=self._estado == EstadoSeguimiento.TERMINADO,
        )

    def avanzar(self, precio_observado: Price) -> ResultadoSeguimiento:
        """Comparar el nuevo precio únicamente con los hijos del nodo actual.

        Una no coincidencia deja intacto el último nodo válido, registra una
        desviación y solicita un nuevo modelo. La coincidencia ambigua o la
        ausencia de precios previstos son errores de configuración, no una
        desviación normal del mercado.
        """
        if self._arbol is None or self._nodo is None:
            raise RuntimeError("Primero hay que iniciar el seguimiento con un árbol.")
        if self._estado in (EstadoSeguimiento.TERMINADO, EstadoSeguimiento.DESVIACION):
            raise RuntimeError("El seguimiento ha finalizado; inicie otro árbol.")
        if not isinstance(precio_observado, Price):
            raise TypeError("El precio observado debe ser common.price.Price.")

        anterior = self._nodo
        hijos = self._arbol.hijos(anterior.id)
        if any(hijo.precio is None for hijo in hijos):
            raise ValueError("No se puede seguir un árbol con hijos sin cotización.")

        candidatos = [hijo for hijo in hijos
                      if self._comparador.coinciden(hijo.precio, precio_observado)]
        if len(candidatos) > 1:
            raise ValueError("Precio ambiguo: coincide con varios hijos del nodo actual.")
        if not candidatos:
            self._estado = EstadoSeguimiento.DESVIACION
            return ResultadoSeguimiento(
                nodo_anterior=anterior,
                nodo_actual=anterior,
                rama=None,
                estado=self._estado,
                requiere_reoptimizacion=True,
            )

        siguiente = candidatos[0]
        rama = self._arbol.camino_hasta(siguiente.id).ramas[-1]
        # Calcular primero la política para evitar mutaciones si la política falla.
        reoptimizar = self._politica.requiere_reoptimizacion(self._arbol, rama, siguiente)
        if not isinstance(reoptimizar, bool):
            raise TypeError("La política debe devolver un bool.")
        estado_nuevo = (EstadoSeguimiento.TERMINADO if not self._arbol.hijos(siguiente.id)
                        else EstadoSeguimiento.EN_CURSO)

        self._nodo = siguiente
        self._estado = estado_nuevo
        return ResultadoSeguimiento(
            nodo_anterior=anterior,
            nodo_actual=siguiente,
            rama=rama,
            estado=estado_nuevo,
            requiere_reoptimizacion=reoptimizar,
        )
