"""Generación binomial de escenarios Multitrip, sin probabilidades supuestas."""

from itertools import product
from typing import Dict, Tuple

from .arbol import Arbol
from .datos_multitrip import DatosMultitrip
from .generador_arbol import GeneradorArbol
from .nodo import Nodo
from common.price import Price
from .rama import Rama


class GeneradorMultitrip(GeneradorArbol[DatosMultitrip]):
    """Genera los 2**H caminos de movimientos +incremento / -incremento.

    Los precios se recombinan, pero los estados NO. Cada historia tiene su
    nodo y un solo padre. En H=2 los dos P22 se llaman S22_C1 y S22_C2.

    El sufijo C<i> de un nodo repetido codifica su índice binario dentro
    de los caminos de longitud k (subida=0, bajada=1), NO una probabilidad.
    """

    def generar(self, datos: DatosMultitrip) -> Arbol:
        if not isinstance(datos, DatosMultitrip):
            raise TypeError("GeneradorMultitrip requiere DatosMultitrip.")

        inicial = datos.precio_inicial
        spread = inicial.ask - inicial.bid
        arbol = Arbol(Nodo("S00", 0, "P00", inicial), nombre=f"Multitrip H={datos.horizonte}")
        ids_por_historia: Dict[Tuple[str, ...], str] = {(): "S00"}

        # Construcción por niveles: U (sube) precede a D (baja).
        for k in range(1, datos.horizonte + 1):
            for historia in product(("U", "D"), repeat=k):
                subidas = historia.count("U")
                j = k - subidas + 1
                nombre_precio = f"P{k}{j}"
                nombre_base = f"S{k}{j}"

                # Solo necesitamos sufijo cuando varias historias comparten precio.
                indice_camino = sum((bit == "D") * (1 << (k - i - 1))
                                    for i, bit in enumerate(historia))
                repetido = 0 < subidas < k
                id_nodo = f"{nombre_base}_C{indice_camino}" if repetido else nombre_base

                desplazamiento = datos.incremento * (2 * subidas - k)
                bid = inicial.bid + desplazamiento
                nodo = Nodo(id_nodo, k, nombre_precio, Price(bid, bid + spread))
                arbol.agregar_nodo(nodo)

                id_padre = ids_por_historia[historia[:-1]]
                etiqueta = "sube" if historia[-1] == "U" else "baja"
                arbol.agregar_rama(Rama(id_padre, id_nodo, etiqueta))
                ids_por_historia[historia] = id_nodo

        arbol.validar()
        return arbol
