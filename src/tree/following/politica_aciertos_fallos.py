"""Política de seguimiento para árboles de aciertos sucesivos y fallos."""

from tree.arbol import Arbol
from tree.nodo import Nodo
from tree.rama import Rama
from .politica_seguimiento import PoliticaSeguimiento


class PoliticaAciertosFallos(PoliticaSeguimiento):
    """Acierto intermedio: continuar. Fallo o último acierto: reoptimizar."""

    def requiere_reoptimizacion(self, arbol: Arbol, rama: Rama, nodo: Nodo) -> bool:
        if rama.etiqueta not in ("acierto", "fallo"):
            raise ValueError(f"Etiqueta de rama inesperada: {rama.etiqueta!r}.")
        return rama.etiqueta == "fallo" or not arbol.hijos(nodo.id)
