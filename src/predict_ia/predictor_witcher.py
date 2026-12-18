from decimal import Decimal
from typing import Callable, List, Optional

from market.candle import Candle
from market.price import Price
from .predictor_base import PredictorBase


class PredictorWitcher(PredictorBase):
    """
    Predictor de depuración/backtest con acceso a velas futuras.

    Modos:
      - 'siempre_acierto'
      - 'siempre_fallo'
      - 'mixto' (alterna por instante)
    """

    def __init__(
        self,
        velas: List[Candle],
        instante_inicial: int,
        modo: str = 'mixto',
        regla_acierto: Optional[Callable[[int], bool]] = None,
    ):
        if modo not in ('siempre_acierto', 'siempre_fallo', 'mixto'):
            raise ValueError(f"modo desconocido: {modo}")

        self._velas = velas
        self._instante = instante_inicial
        self._modo = modo
        self._regla_acierto = regla_acierto

    def predecir(
        self,
        historial: List[Candle],
        precio_actual: Price,
        n_horizonte: int,
    ) -> List[Price]:
        instante_actual = self._instante
        self._instante += 1

        pred: List[Price] = []

        for h in range(1, n_horizonte + 1):
            idx_real = instante_actual + h
            real_k = self._precio_real_futuro(idx_real, precio_actual)

            if self._es_acierto(instante_actual):
                pred.append(real_k)
            else:
                pred.append(self._precio_opuesto(precio_actual, real_k))

        return pred

    def _es_acierto(self, instante_actual: int) -> bool:
        if self._regla_acierto is not None:
            return self._regla_acierto(instante_actual)

        if self._modo == 'siempre_acierto':
            return True
        if self._modo == 'siempre_fallo':
            return False

        # mixto: alterna por instante (par=acierto, impar=fallo)
        return instante_actual % 2 == 0

    def _precio_real_futuro(self, idx: int, precio_actual: Price) -> Price:
        if 0 <= idx < len(self._velas):
            # k+h: usamos open de la vela futura
            return self._velas[idx].open

        # fuera de rango: fallback plano
        return Price(bid=precio_actual.bid, ask=precio_actual.ask)

    @staticmethod
    def _precio_opuesto(precio_actual: Price, precio_real: Price) -> Price:
        # reflejo respecto a precio_actual para forzar error controlado
        delta_bid = precio_real.bid - precio_actual.bid
        bid_opuesto = precio_actual.bid - delta_bid

        spread_real = precio_real.ask - precio_real.bid
        if spread_real <= Decimal('0'):
            spread_real = Decimal('0.00012')

        ask_opuesto = bid_opuesto + spread_real
        return Price(bid=bid_opuesto, ask=ask_opuesto)