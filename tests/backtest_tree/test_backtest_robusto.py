"""Prueba de integración de BackTestRobusto con cinco Range Bars.

Colocar en ``modelo_control/unit_test/test_backtest_robusto.py`` y ejecutar,
desde la raíz ``modelo_control``::

    python -m unittest unit_test.test_backtest_robusto -v

La prueba usa el predictor determinista REAL incluido en ControladorRobusto y
comprueba explícitamente la secuencia de radios derivada de los ciclos
madurados. No fija qué operaciones debe elegir el MILP.
"""

from datetime import datetime
from decimal import Decimal
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from back_test.backtest_robusto import BackTestRobusto
from back_test.serie_velas_simple import SerieVelasSimple
from mcpa.controlador_robusto import CalculadorRadioCausal, ControladorRobusto


P0 = Decimal('1.25000')
SPREAD = Decimal('0.00012')
INCREMENTO = Decimal('0.00100')
T0 = datetime(2026, 12, 3, 9, 0, 0)


class TestBackTestRobusto(unittest.TestCase):
    def test_01_cinco_velas_evolucion(self):
        """Recorre cinco velas U-D-U-D y conserva toda la evolución robusta."""
        # Cuatro movimientos producen cinco velas/open de estado:
        #   k=0 1.25000
        #   k=1 1.25100  U
        #   k=2 1.25000  D
        #   k=3 1.25100  U
        #   k=4 1.25000  D
        serie = SerieVelasSimple(
            p0=P0,
            secuencia=[1, 0, 1, 0],
            spread=SPREAD,
            step=INCREMENTO,
            t0=T0,
            intervalo=1,
        )
        self.assertEqual(len(serie.velas()), 5)

        calculador_radio = CalculadorRadioCausal(
            radio_fijo=None,
            radio_min=.05,
            radio_max=.60,
            beta=.25,
        )
        controlador = ControladorRobusto(
            n_horizonte=2,
            incremento=INCREMENTO,
            calculador_radio=calculador_radio,
        )
        backtest = BackTestRobusto(
            serie=serie,
            controlador=controlador,
            n_historico=0,
            verbose=False,
        )

        estados = backtest.ejecutar()
        registros = backtest.registros

        self.assertEqual(len(estados), 5)
        self.assertEqual(len(registros), 5)
        self.assertEqual([e.instante for e in estados], [0, 1, 2, 3, 4])
        self.assertEqual([r.instante for r in registros], [0, 1, 2, 3, 4])
        self.assertEqual([r.indice_vela for r in registros], [0, 1, 2, 3, 4])

        bids_esperados = [
            Decimal('1.25000'),
            Decimal('1.25100'),
            Decimal('1.25000'),
            Decimal('1.25100'),
            Decimal('1.25000'),
        ]
        self.assertEqual([r.precio_bid for r in registros], bids_esperados)

        # PredictorProbabilidadesDeterminista REAL:
        # k=0: p=(.4,.3,.2,.1), camino maduro en k=2 = UD = C1.
        #       Brier=.16+.49+.04+.01=.70 => r=.05+.25*.70=.225
        # k=1: p=(.3,.2,.1,.4), camino maduro en k=3 = DU = C2.
        #       Brier=.09+.04+.81+.16=1.10
        #       media=(.70+1.10)/2=.90 => r=.275
        # k=2: p=(.2,.1,.4,.3), camino maduro en k=4 = UD = C1.
        #       Brier=.04+.81+.16+.09=1.10
        #       media=(.70+1.10+1.10)/3=.966666... => r=.291666...
        radios_esperados = [
            .05,
            .05,
            .225,
            .275,
            .05 + .25 * ((.70 + 1.10 + 1.10) / 3),
        ]
        for estado, esperado in zip(estados, radios_esperados):
            self.assertAlmostEqual(estado.radio, esperado, places=10)

        self.assertEqual(
            [len(e.ciclos_madurados) for e in estados],
            [0, 0, 1, 1, 1],
        )
        ciclos = [e.ciclos_madurados[0] for e in estados[2:]]
        self.assertEqual([c.camino_real for c in ciclos], ['C1', 'C2', 'C1'])
        for ciclo, brier in zip(ciclos, [.70, 1.10, 1.10]):
            self.assertAlmostEqual(ciclo.brier, brier, places=10)

        # El registro del backtest debe ser una copia fiel de la información
        # que entrega el controlador en cada instante.
        for estado, registro in zip(estados, registros):
            self.assertAlmostEqual(registro.radio, estado.radio, places=12)
            self.assertEqual(registro.probabilidades, estado.probabilidades)
            self.assertEqual(registro.q_adversaria, estado.q_adversaria)
            self.assertEqual(registro.eqd_por_camino, estado.eqd_por_camino)
            self.assertAlmostEqual(registro.eq_antes_operar, estado.eq_antes_operar, places=8)
            self.assertAlmostEqual(registro.eq_despues_operar, estado.eq_despues_operar, places=8)
            self.assertAlmostEqual(
                registro.bn_realizado_instante,
                estado.bn_despues_operar - estado.bn_antes_operar,
                places=8,
            )
            self.assertEqual(registro.operaciones_raiz, estado.operaciones_raiz)
            self.assertEqual(registro.ciclos_madurados, estado.ciclos_madurados)

        # Las probabilidades también verifican que el instante entregado por
        # BackTestRobusto es consecutivo y alimenta el predictor real.
        probabilidades_esperadas = [
            {'C0': .4, 'C1': .3, 'C2': .2, 'C3': .1},
            {'C0': .3, 'C1': .2, 'C2': .1, 'C3': .4},
            {'C0': .2, 'C1': .1, 'C2': .4, 'C3': .3},
            {'C0': .1, 'C1': .4, 'C2': .3, 'C3': .2},
            {'C0': .4, 'C1': .3, 'C2': .2, 'C3': .1},
        ]
        for estado, esperado in zip(estados, probabilidades_esperadas):
            for camino, probabilidad in esperado.items():
                self.assertAlmostEqual(
                    estado.probabilidades[camino], probabilidad, places=12
                )

        # El controlador mantiene exactamente los mismos estados que devuelve
        # el backtest y el mercado usado es el del propio controlador.
        self.assertEqual(controlador.estados, estados)
        self.assertIs(backtest.controlador.market, controlador.market)


if __name__ == '__main__':
    unittest.main(verbosity=2)

