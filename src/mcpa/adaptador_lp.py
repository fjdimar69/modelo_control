from decimal import Decimal
from typing import List, Tuple, Union

from lp_model.posiciones import CompraPasada, VentaPasada
from market.buy import Buy
from market.position import Position
from market.sell import Sell

PosicionLP = Union[CompraPasada, VentaPasada]


class AdaptadorLP:
    """
    Traduce las posiciones de Market (Buy/Sell) a las estructuras
    internas de lp_model (CompraPasada/VentaPasada).

    Es el único punto del sistema que conoce ambos dominios.
    Vive en mcpa/ porque el controlador MPC es el orquestador
    que conecta market/ con lp_model/.
    """

    @staticmethod
    def traducir(
        posiciones: List[Position],
    ) -> List[Tuple[int, PosicionLP]]:
        """
        Convierte una lista de Position abiertas en pares
        (ticket, CompraPasada|VentaPasada) para el DifferencesSolver.

        El orden es determinista (ticket ascendente) para que el
        BackTest pueda mapear resultados del solver a tickets reales.

        Parameters
        ----------
        posiciones : Lista de Buy/Sell con lotes aún abiertos.

        Returns
        -------
        Lista ordenada de (ticket, CompraPasada|VentaPasada).
        """
        resultado = []
        for pos in sorted(posiciones, key=lambda p: p.ticket):
            if isinstance(pos, Buy):
                lp_pos = CompraPasada(
                    ticket=pos.ticket,
                    name=f'past_{pos.ticket}',
                    open_ask=pos.open,
                    lotes=float(pos.lots_open),
                )
            else:
                lp_pos = VentaPasada(
                    ticket=pos.ticket,
                    name=f'past_{pos.ticket}',
                    open_bid=pos.open,
                    lotes=float(pos.lots_open),
                )
            resultado.append((pos.ticket, lp_pos))
        return resultado
