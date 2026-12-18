import unittest
from decimal import Decimal
from typing import List, Optional, Tuple

from common.price import Price
from lp_model.posiciones import CompraPasada, Venta, VentaPasada
from lp_model.differences_solver import DifferencesSolver
from lp_model.resultado import ProblemaSolver, ResultadoSolver
from drawing.forex_drawing import ForexDrawing
from lp_model import EstrategiaCustom, EstrategiaMaximinFallo


class TestDifferencesSolver(unittest.TestCase):
    SPREAD = Decimal('0.00012')
    PIP_SIZE = Decimal('0.00001')
    STEP = Decimal('0.00100')

    @classmethod
    def calcular_precios_acierto_fallo(
        cls,
        precio_inicial: Price,
        secuencia: List[int],
    ) -> Tuple[List[Price], List[Price]]:
        """
        Calcula precios de acierto y fallo (k=1..N) como listas de Price.

        Convención:
        - 1: acierto sube (+STEP), fallo baja (-STEP)
        - 0: acierto baja (-STEP), fallo sube (+STEP)
        """
        if any(m not in (0, 1) for m in secuencia):
            raise ValueError("La secuencia solo puede contener 0 (baja) o 1 (sube).")

        precios_acierto: List[Price] = []
        precios_fallo: List[Price] = []

        nodo_previo_bid = precio_inicial.bid
        for mov in secuencia:
            if mov == 1:
                bid_acierto = nodo_previo_bid + cls.STEP
                bid_fallo = nodo_previo_bid - cls.STEP
            else:
                bid_acierto = nodo_previo_bid - cls.STEP
                bid_fallo = nodo_previo_bid + cls.STEP

            precios_acierto.append(Price(bid=bid_acierto, ask=bid_acierto + cls.SPREAD))
            precios_fallo.append(Price(bid=bid_fallo, ask=bid_fallo + cls.SPREAD))

            nodo_previo_bid = bid_acierto

        return precios_acierto, precios_fallo

    @classmethod
    def solve_a_secuencia(self, precio_inicial:Price, secuencia):
        
        precios_acierto, precios_fallo = self.calcular_precios_acierto_fallo(
            precio_inicial=precio_inicial,
            secuencia=secuencia,
        )

        solver = DifferencesSolver(
            spread=self.SPREAD,
            estrategia=EstrategiaCustom(),
            solver_name='SCIP',
            lots_max=0.1,
            pip_size=self.PIP_SIZE,
        )
        solver.set_precio_inicial(precio_inicial)
        solver.set_precios(precios_acierto, precios_fallo)

        n = len(secuencia)
        trayectoria_acierto = [0.0] * n
        trayectoria_fallo = [0.0] * n

        par = solver.solve(
            trayectoria_acierto=trayectoria_acierto,
            trayectoria_fallo=trayectoria_fallo,
            bn_acumulado=0.0,
            verbose=False,
        )

        self.assertIsNotNone(par, 'solve() devolvió None (modelo infactible).')
        problema, res = par

        # Gráfica 2: Solver
        ForexDrawing().draw(
            problema=problema,
            solucion=res,
            titulo='test_sube_baja — Solver y posiciones',
            mostrar=True,
        )

    def test_sube_baja_sube_baja_sube(self):
        precio_inicial = Price(
            bid=Decimal('1.25000'),
            ask=Decimal('1.25012'),
        )
        secuencia = [1, 0, 1, 0, 1]
        self.solve_a_secuencia(precio_inicial, secuencia)


if __name__ == '__main__':
    unittest.main()
