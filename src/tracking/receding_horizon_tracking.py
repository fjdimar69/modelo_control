"""SPEC-012B: reoptimizar desde el estado real y aplicar solo la raíz."""

from tracking.contracts import Action, TrackingContext, TrackingDecision
from tracking.policy import TrackingPolicy


class RecedingHorizonTracking(TrackingPolicy):
    @property
    def requiere_clasificacion(self) -> bool:
        return False

    def decidir(self, contexto: TrackingContext) -> TrackingDecision:
        return TrackingDecision(
            Action.START_PLAN if contexto.plan is None else Action.REOPTIMIZE,
            'Nueva optimización desde el estado real; ejecutar exclusivamente k=0.',
            nuevo_ciclo=True,
        )
