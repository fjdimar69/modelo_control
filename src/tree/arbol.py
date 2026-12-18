"""Estructura genérica de árbol de estados, sin lógica de predicción ni MILP."""

from __future__ import annotations

from collections import deque
from typing import Dict, List, Optional, Tuple

from .camino import Camino
from .nodo import Nodo
from .rama import Rama
from common.price import Price


class Arbol:
    """Árbol enraizado de estados de decisión.

    Cada nodo distinto de la raíz tiene exactamente UN padre. Cuando dos
    recorridos llegan al mismo precio, se crean nodos de estado distintos
    (p. ej., S22_C1 y S22_C2) con el mismo nombre_precio='P22'.

    Añadir nodos y ramas es responsabilidad de los generadores (paso 2).
    La clase no conoce Market, MPC, OR-Tools ni políticas de inversión.
    """

    def __init__(self, raiz: Nodo, nombre: str = "") -> None:
        self.nombre = nombre
        self._raiz_id = raiz.id
        self._nodos: Dict[str, Nodo] = {raiz.id: raiz}
        self._hijos: Dict[str, List[str]] = {raiz.id: []}
        self._padres: Dict[str, Optional[str]] = {raiz.id: None}
        self._ramas: Dict[Tuple[str, str], Rama] = {}

    @property
    def raiz(self) -> Nodo:
        return self._nodos[self._raiz_id]

    @property
    def nodos(self) -> Tuple[Nodo, ...]:
        return tuple(self._nodos.values())

    @property
    def ramas(self) -> Tuple[Rama, ...]:
        return tuple(self._ramas.values())

    def agregar_nodo(self, nodo: Nodo) -> None:
        if nodo.id in self._nodos:
            raise ValueError(f"El nodo {nodo.id!r} ya existe.")
        self._nodos[nodo.id] = nodo
        self._hijos[nodo.id] = []
        self._padres[nodo.id] = None

    def obtener_nodo(self, id_nodo: str) -> Nodo:
        return self._nodos[id_nodo]

    def buscar_por_precio(self, nombre_precio: str) -> Tuple[Nodo, ...]:
        """Devuelve todos los estados que comparten una etiqueta de precio."""
        return tuple(n for n in self._nodos.values() if n.nombre_precio == nombre_precio)

    def buscar_por_cotizacion(self, precio: Price) -> Tuple[Nodo, ...]:
        """Busca estados con los mismos bid/ask, aunque sean distintos objetos.

        ``Price`` no implementa igualdad por valor, así que se comparan
        explícitamente sus propiedades ``bid`` y ``ask``.
        Los nodos sin precio se omiten.
        """
        if not isinstance(precio, Price):
            raise TypeError("La cotización buscada debe ser common.price.Price.")
        return tuple(
            nodo for nodo in self._nodos.values()
            if nodo.precio is not None
            and nodo.precio.bid == precio.bid
            and nodo.precio.ask == precio.ask
        )

    def agregar_rama(self, rama: Rama) -> None:
        if rama.origen not in self._nodos or rama.destino not in self._nodos:
            raise ValueError("Los dos nodos deben existir antes de agregar su rama.")
        if rama.destino == self._raiz_id:
            raise ValueError("La raíz no puede tener padre.")
        if (rama.origen, rama.destino) in self._ramas:
            raise ValueError("Esta rama ya existe.")
        if self._padres[rama.destino] is not None:
            raise ValueError(f"El estado {rama.destino!r} ya tiene padre. "
                             "Si son historias distintas, cree dos nodos distintos.")
        if self._nodos[rama.origen].instante >= self._nodos[rama.destino].instante:
            raise ValueError("El instante debe aumentar estrictamente en cada rama.")
        self._ramas[(rama.origen, rama.destino)] = rama
        self._hijos[rama.origen].append(rama.destino)
        self._padres[rama.destino] = rama.origen

    def padre(self, id_nodo: str) -> Optional[Nodo]:
        id_padre = self._padres[id_nodo]
        return self._nodos[id_padre] if id_padre is not None else None

    def hijos(self, id_nodo: str) -> Tuple[Nodo, ...]:
        return tuple(self._nodos[x] for x in self._hijos[id_nodo])

    def hojas(self) -> Tuple[Nodo, ...]:
        """Nodos sin hijos (en un árbol completo son los terminales)."""
        return tuple(self._nodos[x] for x, hijos in self._hijos.items() if not hijos)

    def validar(self) -> None:
        """Exige un único árbol conectado antes de recorrer sus circuitos."""
        if len(self._ramas) != len(self._nodos) - 1:
            raise ValueError("El árbol está incompleto: faltan ramas.")
        visitados = {self._raiz_id}
        pendientes = deque([self._raiz_id])
        while pendientes:
            actual = pendientes.popleft()
            for hijo in self._hijos[actual]:
                if hijo not in visitados:
                    visitados.add(hijo)
                    pendientes.append(hijo)
        if len(visitados) != len(self._nodos):
            raise ValueError("El árbol contiene nodos desconectados de la raíz.")

    def camino_hasta(self, id_nodo: str) -> Camino:
        """Único camino desde la raíz hasta un estado identificado."""
        if id_nodo not in self._nodos:
            raise KeyError(id_nodo)
        ids: List[str] = []
        actual: Optional[str] = id_nodo
        while actual is not None:
            ids.append(actual)
            actual = self._padres[actual]
        ids.reverse()
        if ids[0] != self._raiz_id:
            raise ValueError("El nodo no está conectado a la raíz.")
        nodos = tuple(self._nodos[x] for x in ids)
        ramas = tuple(self._ramas[(a, b)] for a, b in zip(ids, ids[1:]))
        return Camino(nodos=nodos, ramas=ramas)

    def caminos_terminales(self) -> Tuple[Camino, ...]:
        """Enumera los caminos raíz-hoja, preservando el orden de inserción."""
        self.validar()
        return tuple(self.camino_hasta(hoja.id) for hoja in self.hojas())
