"""Política parametrizable de seguimiento de árboles Multitrip."""

from tree.arbol import Arbol
from tree.nodo import Nodo
from tree.rama import Rama
from .politica_seguimiento import PoliticaSeguimiento


class PoliticaMultitrip(PoliticaSeguimiento):
    """Por defecto reoptimiza en cada nueva Range Bar (horizonte móvil MPC).

    Con reoptimizar_en_cada_paso=False continúa el árbol hasta su hoja.
    Llegar a una hoja siempre solicita un nuevo modelo.
    """

    def __init__(self, reoptimizar_en_cada_paso: bool = True) -> None:
        if not isinstance(reoptimizar_en_cada_paso, bool):
            raise TypeError("reoptimizar_en_cada_paso debe ser bool.")
        self._reoptimizar_en_cada_paso = reoptimizar_en_cada_paso

    @property
    def reoptimizar_en_cada_paso(self) -> bool:
        return self._reoptimizar_en_cada_paso

    def requiere_reoptimizacion(self, arbol: Arbol, rama: Rama, nodo: Nodo) -> bool:
        if rama.etiqueta not in ("sube", "baja"):
            raise ValueError(f"Etiqueta de rama inesperada: {rama.etiqueta!r}.")
        return self._reoptimizar_en_cada_paso or not arbol.hijos(nodo.id)
