import random
from datetime import datetime
from decimal import Decimal
from typing import List

from back_test.serie_velas_base import SerieVelasBase
from back_test.serie_velas_simple import SerieVelasSimple
from market.candle import Candle


class SerieVelasAleatoria(SerieVelasBase):
    """
    Serie de velas sintética con paseo aleatorio (random walk).

    En cada instante el precio sube o baja un step con probabilidad 50/50.
    La semilla fija garantiza reproducibilidad para depuración.

    Delega la construcción de velas en SerieVelasSimple una vez
    generada la secuencia aleatoria.

    Parameters
    ----------
    p0       : Precio bid inicial.
    n        : Número total de velas. Default 100.
    spread   : Spread fijo del instrumento.
    step     : Magnitud del movimiento por instante (default 100 pips).
    semilla  : Semilla del generador aleatorio. Default 42.
    t0       : Timestamp de la primera vela. Default 2024-01-02 08:00:00.
    intervalo: Duración de cada vela en minutos. Default 60 min.
    """

    def __init__(
        self,
        p0: Decimal = Decimal('1.25000'),
        n: int = 100,
        spread: Decimal = Decimal('0.00012'),
        step: Decimal = Decimal('0.00100'),
        semilla: int = 42,
        t0: datetime = datetime(2024, 1, 2, 8, 0, 0),
        intervalo: int = 60,
    ):
        self._spread = spread
        secuencia = self._generar_secuencia(n, semilla)
        self._serie = SerieVelasSimple(
            p0=p0,
            secuencia=secuencia,
            spread=spread,
            step=step,
            t0=t0,
            intervalo=intervalo,
        )

    @staticmethod
    def _generar_secuencia(n: int, semilla: int) -> List[int]:
        """Genera n-1 movimientos aleatorios (1=sube, 0=baja) con semilla fija."""
        rng = random.Random(semilla)
        return [1 if rng.random() >= 0.5 else 0 for _ in range(n - 1)]

    @property
    def spread(self) -> Decimal:
        return self._spread

    def velas(self) -> List[Candle]:
        return self._serie.velas()
