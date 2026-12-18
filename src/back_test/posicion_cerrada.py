from dataclasses import dataclass
from decimal import Decimal


@dataclass
class PosicionCerrada:
    """Registro histórico inmutable de una posición cerrada."""
    ticket: int
    tipo: str
    precio_apertura: Decimal
    precio_cierre: Decimal
    lotes: float
    instante_apertura: int
    instante_cierre: int
    beneficio_neto: float     # en pips x lotes
