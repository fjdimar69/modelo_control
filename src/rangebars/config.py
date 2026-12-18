"""Configuración inmutable del proceso de range bars."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PriceSide(str, Enum):
    """Precio de los ticks usado para construir las barras.

    BID es el precio de los gráficos y velas de MetaTrader (comparable con
    las range bars de velas M1). MID = (bid+ask)/2.
    """

    BID = "bid"
    ASK = "ask"
    MID = "mid"


@dataclass(frozen=True, slots=True)
class RangeBarConfig:
    """Parámetros de la transformación velas -> range bars.

    Atributos
    ---------
    r_pips:
        Tamaño de la range bar en pips. Un pip es la mínima variación del
        precio (10**-digits). Con digits=5, r_pips=100 -> R = 0.00100.
    digits:
        Número de decimales del precio del instrumento (5 en EURUSD, 3 en USDJPY).
    candle_duration_s:
        Duración de cada vela temporal en segundos (60 para velas de 1 minuto).
        Se usa para interpolar la hora de apertura de las range bars dentro de
        una vela.
    gap_threshold_s:
        Si entre la hora de una vela y la de la anterior pasan MÁS de estos
        segundos, la vela es un "gap" (fin de semana, cierre de mercado...).
        La range bar que atraviesa el gap y las que nacen en el salto de precio
        se marcan con gap=True.
    """

    r_pips: int
    digits: int
    candle_duration_s: int = 60
    gap_threshold_s: int = 3600

    def __post_init__(self) -> None:
        if not isinstance(self.r_pips, int) or self.r_pips <= 0:
            raise ValueError("r_pips debe ser un entero > 0")
        if not isinstance(self.digits, int) or not 0 <= self.digits <= 8:
            raise ValueError("digits debe ser un entero entre 0 y 8")
        if self.candle_duration_s <= 0:
            raise ValueError("candle_duration_s debe ser > 0")
        if self.gap_threshold_s < self.candle_duration_s:
            raise ValueError("gap_threshold_s debe ser >= candle_duration_s")

    @property
    def scale(self) -> int:
        """Factor precio -> pips enteros (10**digits)."""
        return 10 ** self.digits

    @property
    def r_price(self) -> float:
        """Tamaño R expresado en precio (solo informativo)."""
        return self.r_pips / self.scale
