import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from back_test.backtest import BackTest
from back_test.serie_velas_aleatoria import SerieVelasAleatoria
from lp_model import EstrategiaCustom
from mcpa.controlador import ControladorMPC
from mcpa.trayectoria_acierto import TrayectoriaAcierto
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia.predictor_simple import PredictorSimple
from predict_ia.predictor_witcher import PredictorWitcher


from drawing.serie_drawing import SerieDrawing

class TestLazoAbierto(unittest.TestCase):

    def test_siempre_acierto(self):
        # 2.1 Crea quince velas
        serie = SerieVelasAleatoria(
            p0=Decimal("1.25000"),
            n=20,
            spread=Decimal("0.00012"),
            step=Decimal("0.00100"),
            semilla=42,
        )

        # Dibujar velas para depuración
        # SerieDrawing().draw(
        #     serie=serie,
        #     titulo="Test lazo abierto - serie de 15 velas",
        #     mostrar=True,
        #     guardar_en=None,
        # )


        velas = serie.velas()
        el_predictor = PredictorWitcher(
            velas=velas,
            instante_inicial=10,    # igual a n_historico de BackTest
            modo='siempre_acierto', #  'siempre_acierto' / 'siempre_fallo' / 'mixto'
        )

        controlador = ControladorMPC(
            predictor=el_predictor,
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
            spread=Decimal("0.00012"),
            lots_max=0.1,
        )

        # EL CONTROLADOR CONOCE TODAS LAS VELAS, PARA DEPURAR ESCENARIOS FORZADOS ===
        controlador.set_candles(serie.velas())
        #============================================================================


        # 2.2 Ejecutamos el controlador desde el instante 10 hasta el final
        bt = BackTest(
            serie=serie,
            controlador=controlador,
            n_historico=10,  # hace que el bucle arranque en i=10
            debug=True,
        )

        estados = bt.ejecutar()

        self.assertEqual(len(serie.velas()), 15)
        self.assertEqual(len(estados), 5)
        self.assertEqual(estados[0].instante, 10)
        self.assertEqual(estados[-1].instante, 14)


if __name__ == "__main__":
    unittest.main(verbosity=2)
