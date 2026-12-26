"""Contratos de consulta y evidencia de SPEC-012A, sin objetos vivos de Market."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from lp_model.resultado import ProblemaSolver, ResultadoSolver
from market.market import MagnitudesMarket
from market.price import Price
from mcpa.estado import OperacionEjecutada


class Action(Enum):
    START_PLAN = 'start_plan'
    REOPTIMIZE = 'reoptimize'
    EXECUTE_NODE = 'execute_node'
    CLOSE_AND_RESTART = 'close_and_restart'
    ERROR = 'error'


class Event(Enum):
    START = 'inicio'
    SUCCESS = 'acierto'
    FAILURE = 'fallo'
    END = 'fin'
    UNCLASSIFIED = 'sin_clasificar'
    ERROR = 'error'


@dataclass(frozen=True)
class PriceSnapshot:
    bid: Decimal
    ask: Decimal

    @classmethod
    def of(cls, price):
        return cls(price.bid, price.ask)

    def to_price(self):
        return Price(self.bid, self.ask)


@dataclass(frozen=True)
class CandleSnapshot:
    timestamp: datetime
    open: PriceSnapshot
    high: PriceSnapshot
    low: PriceSnapshot
    close: PriceSnapshot
    volume: float

    @classmethod
    def of(cls, candle):
        return cls(candle.timestamp, *(PriceSnapshot.of(getattr(candle, name))
                   for name in ('open', 'high', 'low', 'close')), candle.volume)

    def to_candle(self):
        from common import Candle
        return Candle(self.timestamp, *(getattr(self, name).to_price()
                      for name in ('open', 'high', 'low', 'close')), self.volume)


@dataclass(frozen=True)
class CloseSnapshot:
    close: Decimal
    close_time: datetime
    lots: Decimal


@dataclass(frozen=True)
class PositionSnapshot:
    ticket: int
    tipo: str
    open: Decimal
    open_time: datetime
    lots: Decimal
    lots_open: Decimal
    closes: tuple[CloseSnapshot, ...]


@dataclass(frozen=True)
class MarketSnapshot:
    magnitudes: MagnitudesMarket | None
    bn_acumulado: Decimal
    abiertas: tuple[PositionSnapshot, ...]
    cerradas: tuple[PositionSnapshot, ...]
    eq_real: Decimal | None = None  # Valoración exacta; ausente si no se pudo valorar.


@dataclass(frozen=True)
class CycleState:
    id: str
    origen_i: int
    origen_logico: int
    eq_referencia: Decimal
    estado: str = 'activo'
    motivo_fin: str | None = None


@dataclass(frozen=True)
class PositionBinding:
    posicion: int  # Índice en la tupla ORIGINAL de ResultadoSolver.posiciones.
    ticket: int
    activa: bool = True


@dataclass(frozen=True)
class PlanView:
    id: str
    ciclo_id: str
    origen_i: int
    origen_logico: int
    timestamp: datetime
    horizonte: int
    aciertos: tuple[PriceSnapshot, ...] = ()
    fallos: tuple[PriceSnapshot, ...] = ()
    k: int = -1
    estado: str = 'preparando'
    vinculos: tuple[PositionBinding, ...] = ()
    nodos_ejecutados: tuple[int, ...] = ()


@dataclass(frozen=True)
class OptimizationPlanState:
    vista: PlanView
    bn_inicial: float
    posiciones_previas: tuple[PositionSnapshot, ...]
    precio_inicial: PriceSnapshot
    trayectoria_acierto: tuple | None = None
    trayectoria_fallo: tuple | None = None
    problema: ProblemaSolver | None = None
    resultado: ResultadoSolver | None = None
    status_solver: int | None = None


@dataclass(frozen=True)
class Observation:
    evento: Event
    k: int | None = None
    acierto: PriceSnapshot | None = None
    fallo: PriceSnapshot | None = None


@dataclass(frozen=True)
class TrackingContext:
    i: int
    indice_logico: int
    timestamp: datetime
    precio: PriceSnapshot
    mercado: MarketSnapshot
    ciclo: CycleState | None
    plan: PlanView | None
    observacion: Observation


@dataclass(frozen=True)
class TrackingDecision:
    accion: Action
    motivo: str
    nodo: int | None = None
    nuevo_ciclo: bool | None = None
    umbral: Decimal | None = None  # Evidencia opcional; no implementa una política.


@dataclass(frozen=True)
class ThresholdCheck:
    referencia: Decimal
    U: Decimal
    objetivo_absoluto: Decimal
    delta_observado: Decimal


@dataclass(frozen=True)
class ProposedOperation:
    accion: str
    posicion: int | None
    ticket: int | None
    tipo: str
    lotes: Decimal
    precio: Decimal


@dataclass(frozen=True)
class PhaseRecord:
    fase: str
    ciclo_id: str | None
    plan_id: str | None
    k: int | None
    mercado: MarketSnapshot


@dataclass(frozen=True)
class TrackingRecord:
    ejecucion_id: str
    i: int
    indice_logico: int
    timestamp: datetime
    precio: PriceSnapshot | None  # Ausente si la entrada ni siquiera era una cotización.
    historial: tuple[CandleSnapshot, ...]
    antes: MarketSnapshot
    despues: MarketSnapshot
    observacion: Observation
    decision: TrackingDecision | None
    ciclo_antes: CycleState | None
    ciclo_despues: CycleState | None
    plan_antes: OptimizationPlanState | None
    plan_despues: OptimizationPlanState | None
    fases: tuple[PhaseRecord, ...]
    propuestas: tuple[ProposedOperation, ...]
    operaciones: tuple[OperacionEjecutada, ...]
    comprobacion_umbral: ThresholdCheck | None
    configuracion: tuple
    error: str | None = None

    @property
    def rama_anterior_observada(self) -> str | None:
        """Diagnóstico; nunca habilita ni impide una decisión de la policy.

        La observación estricta conserva su comparación bid/ask. En modo
        clásico se reproduce el diagnóstico BID del sucesor inmediato del
        controlador original, con prioridad de acierto si ambas ramas coinciden.
        """
        if self.observacion.evento == Event.SUCCESS:
            return 'a'
        if self.observacion.evento == Event.FAILURE:
            return 'f'
        if (self.observacion.evento != Event.UNCLASSIFIED or self.precio is None
                or self.plan_antes is None
                or self.i != self.plan_antes.vista.origen_i + 1):
            return None
        for rama, esperado in (('a', self.observacion.acierto),
                               ('f', self.observacion.fallo)):
            if esperado is not None and self.precio.bid == esperado.bid:
                return rama
        return None


class TrackingExecutionError(RuntimeError):
    """El registro conserva los hechos, incluso si Market mutó parcialmente."""

    def __init__(self, record: TrackingRecord):
        self.record = record
        super().__init__(record.error)
