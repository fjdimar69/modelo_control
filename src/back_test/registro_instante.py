from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass
class RegistroInstante:
    """
    Snapshot del estado completo del sistema en cada instante del backtest.
    Sirve de base para el análisis y visualización posterior.
    """
    instante: int
    precio_bid: Decimal
    eq_real: float              # equity real ANTES de aplicar decisiones k=0
    riesgo: Optional[float]     # R óptimo del solver (None si infactible)
    pl0: Optional[float]
    bn0: Optional[float]
    eq0: Optional[float]
    n_posiciones_abiertas: int  # DESPUÉS de aplicar decisiones k=0
    factible: bool
