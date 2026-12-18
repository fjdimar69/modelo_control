"""Generación del árbol de aciertos sucesivos y fallo terminal."""

from .arbol import Arbol
from .datos_aciertos_fallos import DatosAciertosFallos
from .generador_arbol import GeneradorArbol
from .nodo import Nodo
from common.price import Price
from .rama import Rama


class GeneradorAciertosFallos(GeneradorArbol[DatosAciertosFallos]):
    """Genera N fallos terminales y un camino de N aciertos.

    El fallo k se calcula por simetría respecto al acierto k-1:
        bid_fallo_k = 2 * bid_acierto_(k-1) - bid_acierto_k.
    El spread es el del precio inicial y permanece constante en los fallos.
    Se conservan intactos los Price suministrados para los aciertos.
    """

    def generar(self, datos: DatosAciertosFallos) -> Arbol:
        if not isinstance(datos, DatosAciertosFallos):
            raise TypeError("GeneradorAciertosFallos requiere DatosAciertosFallos.")

        inicial = datos.precio_inicial
        spread = inicial.ask - inicial.bid
        arbol = Arbol(Nodo("S00", 0, "P00", inicial), nombre="Aciertos/Fallos")

        id_acierto_anterior = arbol.raiz.id
        bid_acierto_anterior = inicial.bid
        for k, precio_acierto in enumerate(datos.precios_acierto, start=1):
            bid_fallo = 2 * bid_acierto_anterior - precio_acierto.bid
            precio_fallo = Price(bid_fallo, bid_fallo + spread)

            # Fallo primero para enumerar los caminos fallo_1,...,fallo_N,éxito.
            fallo = Nodo(f"S{k}f", k, f"P{k}f", precio_fallo)
            acierto = Nodo(f"S{k}a", k, f"P{k}a", precio_acierto)
            arbol.agregar_nodo(fallo)
            arbol.agregar_nodo(acierto)
            arbol.agregar_rama(Rama(id_acierto_anterior, fallo.id, "fallo"))
            arbol.agregar_rama(Rama(id_acierto_anterior, acierto.id, "acierto"))

            id_acierto_anterior = acierto.id
            bid_acierto_anterior = precio_acierto.bid

        arbol.validar()
        return arbol
