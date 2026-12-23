import os
import sys
import unittest
from decimal import Decimal
from typing import List
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from back_test.serie_velas_aleatoria import SerieVelasAleatoria
from lp_model import EstrategiaCustom
from market.price import Price
from mcpa.controlador_acierto_fallo import ControladorAciertoFallo
from mcpa.trayectoria_acierto import TrayectoriaAcierto
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta


class PredictorFalloK1:
    """
    Predictor de prueba:
    - 1ª llamada: fuerza fallo en k=1 (precio opuesto al real).
    - Resto: devuelve precios reales (acierto).
    """

    def __init__(self, velas, instante_inicial: int, spread: Decimal):
        self._velas = velas
        self._instante = instante_inicial
        self._spread = spread
        self.n_llamadas = 0

    def predecir(self, historial, precio_actual: Price, n_horizonte: int) -> List[Price]:
        instante_actual = self._instante
        self._instante += 1
        self.n_llamadas += 1

        pred = []
        primera_llamada = self.n_llamadas == 1

        for h in range(1, n_horizonte + 1):
            idx = instante_actual + h
            if 0 <= idx < len(self._velas):
                real = self._velas[idx].open
            else:
                real = Price(bid=precio_actual.bid, ask=precio_actual.ask)

            if primera_llamada:
                # Reflejo respecto a precio_actual para forzar fallo
                delta = real.bid - precio_actual.bid
                bid = precio_actual.bid - delta
                ask = bid + self._spread
                pred.append(Price(bid=bid, ask=ask))
            else:
                pred.append(real)

        return pred


class TestControladorAciertoFallo(unittest.TestCase):

    def test_falla_en_k1_reoptimiza(self):
        spread = Decimal("0.00012")

        serie = SerieVelasAleatoria(
            p0=Decimal("1.25000"),
            n=20,
            spread=spread,
            step=Decimal("0.00100"),
            semilla=42,
        )
        velas = serie.velas()

        predictor = PredictorFalloK1(
            velas=velas,
            instante_inicial=10,
            spread=spread,
        )

        controlador = ControladorAciertoFallo(
            predictor=predictor,
            calculador_trayectoria_acierto=TrayectoriaAcierto(),
            calculador_trayectoria_fallo=TrayectoriaFalloPropuesta(
                escalon_user=6.0,
                gamma=0.25,
                lotes_max=0.1,
                range_price=0.00100,
                spread=0.00012,
                pip_size=0.00001,
                escenario="f",
            ),
            estrategia=EstrategiaCustom(),
            n_horizonte=5,
            spread=spread,
            lots_max=0.1,
        )
        controlador.set_candles(velas)

        with patch("drawing.predictor_drawing.PredictorDrawing.draw", return_value=None), \
             patch("drawing.forex_drawing.ForexDrawing.draw", return_value=None):

            # i=10 -> crea plan inicial y optimiza
            i = 10
            historial = velas[i - 10:i]
            precio_actual = velas[i - 1].close
            timestamp = velas[i].timestamp
            r0 = controlador.ejecutar(
                instante=i,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

            # i=11 -> debe detectar fallo en k=1 y reoptimizar
            i = 11
            historial = velas[i - 10:i]
            precio_actual = velas[i - 1].close
            timestamp = velas[i].timestamp
            r1 = controlador.ejecutar(
                instante=i,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

        self.assertIsNotNone(r0)
        self.assertIsNotNone(r1)

        # Si falló en k=1, en la segunda llamada debió volver a predecir (reoptimizar)
        self.assertEqual(predictor.n_llamadas, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)