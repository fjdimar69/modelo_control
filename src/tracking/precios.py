"""Comparación exacta bid/ask y reloj causal, sin elegir ramas por cercanía."""

from datetime import datetime
from decimal import Decimal

from common.price import Price
from tracking.contracts import Event, Observation, PlanView
from tree.following.comparador_precios import ComparadorPrecios


def validar_precio(precio):
    if not isinstance(precio, Price):
        raise TypeError('Se requiere common.Price o market.Price.')
    for valor in (precio.bid, precio.ask):
        if not isinstance(valor, Decimal) or not valor.is_finite() or valor <= 0:
            raise ValueError('Bid/ask deben ser Decimal finitos positivos.')
    if precio.ask <= precio.bid:
        raise ValueError('El ask debe superar al bid.')


def validar_reloj(i, timestamp, historial, anterior):
    if isinstance(i, bool) or not isinstance(i, int) or i < 0:
        raise ValueError('i debe ser un entero no negativo.')
    if not isinstance(timestamp, datetime):
        raise TypeError('timestamp debe ser datetime.')
    if anterior is not None and (i != anterior.i + 1 or timestamp <= anterior.timestamp):
        raise ValueError('Salto de i o timestamp no estrictamente creciente.')
    tiempos = [vela.timestamp for vela in historial]
    if any(t >= timestamp for t in tiempos) or any(a >= b for a, b in zip(tiempos, tiempos[1:])):
        raise ValueError('Histórico no causal o timestamps desordenados.')
    if historial:
        validar_precio(historial[-1].close)


def observar(plan: PlanView | None, i, precio, clasificar):
    if plan is None:
        return Observation(Event.START)
    k = i - plan.origen_i
    if k != plan.k + 1 or k <= 0:
        raise ValueError('Índice temporal incompatible con el plan.')
    if k > plan.horizonte:
        return Observation(Event.END, k)
    if len(plan.aciertos) != plan.horizonte or len(plan.fallos) != plan.horizonte:
        raise ValueError('Ramas inexistentes o incompletas.')
    a, f = plan.aciertos[k - 1], plan.fallos[k - 1]
    if not clasificar:
        return Observation(Event.UNCLASSIFIED, k, a, f)
    validar_precio(a.to_price())
    validar_precio(f.to_price())
    comparador = ComparadorPrecios()  # Decimal(0), en unidades de precio.
    acierto = comparador.coinciden(a.to_price(), precio)
    fallo = comparador.coinciden(f.to_price(), precio)
    if acierto == fallo:
        raise ValueError('Precio ambiguo entre ramas.' if acierto else 'Precio fuera del árbol.')
    return Observation(Event.SUCCESS if acierto else Event.FAILURE, k, a, f)
