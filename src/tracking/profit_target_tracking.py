"""SPEC-012D: umbral de incremento real, independiente de la optimización."""

from dataclasses import dataclass
from decimal import Decimal

from tracking.contracts import Action, Event, TrackingContext, TrackingDecision
from tracking.policy import TrackingPolicy


@dataclass(frozen=True)
class ProfitTargetTracking(TrackingPolicy):
    """U en puntos por lote, con q=.00001, igual que el EQ del proyecto."""

    U: Decimal
    unidad: str = 'puntos_lote'

    def __post_init__(self):
        if not isinstance(self.U, Decimal):
            raise TypeError('U debe ser Decimal en unidades de equity del proyecto.')
        if not self.U.is_finite() or self.U <= 0:
            raise ValueError('U debe ser finito y estrictamente positivo.')
        if self.unidad != 'puntos_lote':
            raise ValueError('Unidad incompatible: se requieren puntos por lote con q=.00001.')

    @property
    def requiere_clasificacion(self) -> bool:
        return True

    def decidir(self, contexto: TrackingContext) -> TrackingDecision:
        eq = contexto.mercado.eq_real
        if not isinstance(eq, Decimal) or not eq.is_finite():
            return TrackingDecision(Action.ERROR, 'No hay equity real exacto utilizable.')
        evento, k = contexto.observacion.evento, contexto.observacion.k
        if contexto.plan is None and contexto.ciclo is None and evento == Event.START:
            if contexto.mercado.abiertas:
                return TrackingDecision(
                    Action.ERROR, 'Posiciones abiertas al inicio: se requiere aprobación del propietario.')
            return TrackingDecision(Action.START_PLAN, 'Inicio del ciclo de beneficio antes de k=0.',
                                    nuevo_ciclo=True)
        if (contexto.plan is not None and contexto.ciclo is not None
                and type(k) is int and 1 <= k <= contexto.plan.horizonte):
            if evento == Event.FAILURE:
                return TrackingDecision(
                    Action.REOPTIMIZE, 'Fallo: no se comprueba U ni se ejecuta Pkf; conservar ciclo y referencia.',
                    nuevo_ciclo=False)
            if evento == Event.SUCCESS:
                referencia = contexto.ciclo.eq_referencia
                if not isinstance(referencia, Decimal) or not referencia.is_finite():
                    return TrackingDecision(Action.ERROR, 'Referencia de equity no utilizable.')
                if eq - referencia >= self.U:
                    return TrackingDecision(
                        Action.CLOSE_AND_RESTART, 'Umbral alcanzado antes de Pka: liquidar e iniciar ciclo nuevo.',
                        nuevo_ciclo=True, umbral=self.U)
                if k == contexto.plan.horizonte:
                    return TrackingDecision(
                        Action.REOPTIMIZE, 'Último acierto sin umbral: omitir PNa y conservar ciclo y referencia.',
                        nuevo_ciclo=False, umbral=self.U)
                return TrackingDecision(Action.EXECUTE_NODE, 'Acierto sin umbral: ejecutar Pka.',
                                        nodo=k, umbral=self.U)
        return TrackingDecision(Action.ERROR, 'Evento o nodo incompatible con el ciclo de beneficio.')
