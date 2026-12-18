from dataclasses import dataclass
from decimal import Decimal


@dataclass
class PosicionAbierta:
    """Posición actualmente abierta en el mercado simulado."""
    ticket: int
    tipo: str                 # 'compra' | 'venta'
    precio_apertura: Decimal  # ask para compras, bid para ventas
    lotes: float
    instante_apertura: int
