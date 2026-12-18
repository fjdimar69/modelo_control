from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional

from market.candle import Candle
from market.position import Position
from market.price import Price


@dataclass
class EstadoControlador:
    """
    Encapsula el estado completo del sistema en el instante k=0
    de cada ejecución del controlador MPC.

    El controlador rellena los campos opcionales (precios_acierto,
    precios_fallo, trayectoria) antes de llamar al solver, dejándolos
    disponibles para que BackTest los use en los dibujos de depuración.

    Attributes
    ----------
    instante            : Índice temporal actual en la serie de velas.
    precio_actual       : Precio de apertura de la vela k=0 (bid y ask).
    historial           : Últimas N velas reales (entrada del predictor).
    posiciones_abiertas : Posiciones abiertas en Market (Buy/Sell).
    precios_acierto     : Precios predichos k=1..N (rellena el controlador).
    precios_fallo       : Precios de fallo k=1..N (rellena el controlador).
    trayectoria         : Equity mínimo exigido k=1..N (rellena el controlador).
    """
    instante: int
    precio_actual: Price
    historial: List[Candle]
    posiciones_abiertas: List[Position] = field(default_factory=list)

    # Magnitudes antes de operar en el intante actual
    pl_antes_operar : Optional[Decimal] = field(default=None)
    eq_antes_operar: Optional[Decimal] = field(default=None)

    # Magnitudes después de operar en el instante actual
    pl_despues_operar : Optional[Decimal] = field(default=None)
    eq_despues_operar: Optional[Decimal] = field(default=None)
    bn_al_cerrar: Optional[Decimal] = field(default=None)   # Beneficio neto al cerrar posiciones abiertas en k=0, para análisis de aciertos/fallos

    # Campos enriquecidos por el controlador antes de llamar al solver
    precios_acierto: Optional[List[Price]] = field(default=None)
    precios_fallo: Optional[List[Price]] = field(default=None)
    trayectoria_acierto: Optional[List[float]] = field(default=None)
    trayectoria_fallo: Optional[List[float]] = field(default=None)

    # Campos enriquecidos por el controlador después de llamar al solver
    eq_acierto_k1: Optional[Decimal] = field(default=None)
    eq_fallo_k1: Optional[Decimal] = field(default=None)



