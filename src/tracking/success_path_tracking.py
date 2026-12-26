"""SPEC-012C: seguir aciertos intermedios; reoptimizar en fallo o terminal."""

from tracking.contracts import Action, Event, TrackingContext, TrackingDecision
from tracking.policy import TrackingPolicy


class SuccessPathTracking(TrackingPolicy):
    @property
    def requiere_clasificacion(self) -> bool:
        return True

    def decidir(self, contexto: TrackingContext) -> TrackingDecision:
        evento, k = contexto.observacion.evento, contexto.observacion.k
        if contexto.plan is None and evento == Event.START:
            return TrackingDecision(Action.START_PLAN, 'Inicio del seguimiento.', nuevo_ciclo=True)
        if contexto.plan is not None and type(k) is int and 1 <= k <= contexto.plan.horizonte:
            if evento == Event.SUCCESS:
                if k < contexto.plan.horizonte:
                    return TrackingDecision(Action.EXECUTE_NODE, 'Acierto intermedio del plan activo.', nodo=k)
                return TrackingDecision(
                    Action.REOPTIMIZE, 'Último acierto: omitir PNa y reoptimizar desde el estado real.',
                    nuevo_ciclo=True)
            if evento == Event.FAILURE:
                return TrackingDecision(
                    Action.REOPTIMIZE, 'Fallo: abandonar el plan sin ejecutar su nodo de fallo.',
                    nuevo_ciclo=True)
        return TrackingDecision(Action.ERROR, 'Evento o nodo incompatible con el seguimiento de aciertos.')
