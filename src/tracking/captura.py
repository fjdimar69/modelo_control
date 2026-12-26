"""Snapshots escalares y adaptación de presentación sin volver a resolver."""

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from market.buy import Buy
from market.sell import Sell
from tracking.contracts import (
    CloseSnapshot, MarketSnapshot, PositionSnapshot, PhaseRecord,
)


def posicion_snapshot(posicion):
    if not isinstance(posicion, (Buy, Sell)):
        raise TypeError('Tipo de posición no soportado por el adaptador nominal.')
    return PositionSnapshot(
        posicion.ticket, 'compra' if isinstance(posicion, Buy) else 'venta',
        posicion.open, posicion.open_time, posicion.lots, posicion.lots_open,
        tuple(CloseSnapshot(c.close, c.close_time, c.lots) for c in posicion.closes),
    )


def snapshot(market, precio, *, valorar=True):
    magnitudes = market.magnitudes(precio) if valorar else None
    return MarketSnapshot(magnitudes, market.bn_acumulado,
                          tuple(posicion_snapshot(p) for p in market.positions_open),
                          tuple(posicion_snapshot(p) for p in market.positions_closed),
                          eq_real=market.eq_real(precio) if valorar else None)


def freeze_config(value):
    """Solo datos declarativos: no retener ni copiar contextos/variables del backend."""
    if isinstance(value, Enum):
        return value.name
    if value is None or isinstance(value, (str, bool, int, float, Decimal)):
        return value
    if isinstance(value, dict):
        return tuple(sorted((str(k), freeze_config(v)) for k, v in value.items()))
    if isinstance(value, (tuple, list)):
        return tuple(freeze_config(v) for v in value)
    return type(value).__module__ + '.' + type(value).__qualname__


def componente_config(objeto):
    if objeto is None:
        return None
    return (type(objeto).__module__ + '.' + type(objeto).__qualname__,
            freeze_config(vars(objeto)))


@dataclass
class ExecutionEvidence:
    """Acumulador privado de un intento; solo se publican sus tuplas congeladas."""
    fases: list = field(default_factory=list)
    propuestas: list = field(default_factory=list)
    operaciones: list = field(default_factory=list)

    def fase(self, nombre, ciclo, plan, mercado, k=None):
        self.fases.append(PhaseRecord(nombre, None if ciclo is None else ciclo.id,
                                     None if plan is None else plan.vista.id, k, mercado))


def estado_para_equity(record):
    """Proyección NUEVA del registro; no cambia EstadoControlador ni los dibujadores."""
    from mcpa.estado import EstadoControlador
    antes, despues = record.antes.magnitudes, record.despues.magnitudes
    return EstadoControlador(
        instante=record.i, indice_logico=record.indice_logico,
        timestamp=record.timestamp,
        precio_actual=None if record.precio is None else record.precio.to_price(),
        historial=[v.to_candle() for v in record.historial],
        pl_antes_operar=None if antes is None else antes.pl,
        eq_antes_operar=None if antes is None else antes.eq,
        bn_acumulado_antes=None if antes is None else antes.bn_acumulado,
        pl_despues_operar=None if despues is None else despues.pl,
        eq_despues_operar=None if despues is None else despues.eq,
        bn_acumulado_despues=None if despues is None else despues.bn_acumulado,
        bn_al_cerrar=record.despues.bn_acumulado - record.antes.bn_acumulado,
        fase='error' if record.error else 'ejecutado', error=record.error,
        operaciones=list(record.operaciones),
    )


def dibujar_plan(plan, **kwargs):
    from drawing.forex_drawing import ForexDrawing
    return ForexDrawing().draw(plan.problema, plan.resultado, mostrar=False, **kwargs)


def dibujar_evolucion(registros, **kwargs):
    from drawing.equity_drawing import EquityDrawing
    return EquityDrawing().draw_evolucion(
        [estado_para_equity(r) for r in registros], mostrar=False,
        indices=[r.indice_logico for r in registros], **kwargs,
    )
