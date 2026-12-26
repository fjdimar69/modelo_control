from dataclasses import dataclass, field
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from common import Candle
from market.position import Position
from market.price import Price
from lp_model.resultado import ProblemaSolver, ResultadoSolver


@dataclass(frozen=True)
class OperacionEjecutada:
    """Evento confirmado por Market, distinto de las decisiones planificadas."""
    accion: str
    ticket: int
    tipo: str
    lotes: Decimal
    precio: Decimal
    timestamp: datetime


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

    # Captura nominal de SPEC-011A; campos opcionales para consumidores previos.
    indice_logico: Optional[int] = None
    timestamp: Optional[datetime] = None
    bn_acumulado_antes: Optional[float] = None
    bn_acumulado_despues: Optional[float] = None
    posiciones_despues: List[Position] = field(default_factory=list)
    problema: Optional[ProblemaSolver] = None
    resultado: Optional[ResultadoSolver] = None
    status_solver: Optional[int] = None
    motivo: Optional[str] = None
    fase: str = 'iniciado'
    error: Optional[str] = None
    operaciones: List[OperacionEjecutada] = field(default_factory=list)
    configuracion: dict = field(default_factory=dict)
    instante_anterior: Optional[int] = None
    rama_anterior_observada: Optional[str] = None

    def __post_init__(self):
        # Solo datos de dominio: nunca se copia el backend de optimización.
        self.precio_actual = deepcopy(self.precio_actual)
        self.historial = deepcopy(self.historial)
        self.posiciones_abiertas = deepcopy(self.posiciones_abiertas)



