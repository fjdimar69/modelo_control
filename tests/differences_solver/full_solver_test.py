import sys
import os
import unittest
from collections import namedtuple

# Asegurar que el paquete modelo_control esté en sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Importar la clase bajo test y la abstracción de estrategia
from lp_model.differences_solver import DifferencesSolver
from lp_model.full_differences_solver import FullDifferencesSolver
from lp_model.differences_solver_estrategias import SolverEstrategia
from lp_model.differences_solver_estrategias import EstrategiaMaximizarAcierto


# Precio simple (suficiente para los tests)
Price = namedtuple("Price", ["bid", "ask"])


class MockStrategy(SolverEstrategia):
    """Estrategia mínima para permitir resolver sin añadir restricciones adicionales."""
    @property
    def escenario_trayectoria(self) -> str:
        return "a"

    def aplicar(self, lp, EQ, N, trayectoria, has_posiciones_pasadas):
        # Crear variable-objetivo acotada y fijarla a 0 para que el problema sea acotado y factible.
        obj = lp.NumVar(0.0, 0.0, "OBJ")
        lp.Minimize(obj)
        return obj


class TestFullDifferencesSolverBasic(unittest.TestCase):
    def setUp(self):
        pass

    def test_solve_returns_result_and_eq_close_present(self):

        # Decide estrategia del modelo de optimización 
        estrategia_optimizacion = EstrategiaMaximizarAcierto()

        self.solver = FullDifferencesSolver(
            spread=0.00012,
            estrategia=estrategia_optimizacion,
            solver_name="SCIP",
            lots_max=0.1,
            pip_size=0.00001,
        )

        # Datos del ejemplo (N=1)
        # k=0 precio actual
        bid0, ask0 = 1.2400, 1.24812
        # k=1 precios acierto / fallo
        bid1_a, ask1_a = 1.24900, 1.24912
        bid1_f, ask1_f = 1.24700, 1.24712

        self.P0 = Price(bid0, ask0)
        self.P1_a = Price(bid1_a, ask1_a)
        self.P1_f = Price(bid1_f, ask1_f)

        self.solver.set_precio_inicial(self.P0)
        self.solver.set_precios(precios_acierto=[self.P1_a], precios_fallo=[self.P1_f])

        trayectoria = [-20.0]  # longitud N=1. Empieza en k=1
        problema_result = self.solver.solve(
            trayectoria_acierto=trayectoria,
            trayectoria_fallo=trayectoria,
            bn_acumulado=0.0,
            verbose=False,
        )
        self.assertIsNotNone(problema_result, "solve() devolvió None")

        problema, resultado = problema_result

        # Tipos
        from lp_model.resultado import ProblemaSolver, ResultadoSolver
        self.assertIsInstance(problema, ProblemaSolver)
        self.assertIsInstance(resultado, ResultadoSolver)

        # Magnitudes contiene (1,'a') y (1,'f')
        self.assertIn((1, 'a'), resultado.magnitudes)
        self.assertIn((1, 'f'), resultado.magnitudes)

        # eq_close debe existir (None o float) dentro de la magnitud para acierto;
        # por diseño esperamos que esté disponible como campo (posiblemente None si no se calculó).
        mag_a = resultado.magnitudes[(1, 'a')]
        self.assertTrue(hasattr(mag_a, "eq_close"))
        # Comprobamos el método de acceso eq_on_close: para 'a' puede devolver float o None
        val_eq_close_a = resultado.eq_on_close(1, 'a')
        # Debe ser None o un float
        self.assertTrue((val_eq_close_a is None) or isinstance(val_eq_close_a, float))

        # Para 'f' normalmente no se define eq_close (esperamos None)
        val_eq_close_f = resultado.eq_on_close(1, 'f')
        self.assertIsNone(val_eq_close_f)

        # Comprobación adicional: pl, bn y eq son floats accesibles
        for key in [(1, 'a'), (1, 'f')]:
            mag = resultado.magnitudes[key]
            self.assertIsInstance(mag.pl, float)
            self.assertIsInstance(mag.bn, float)
            self.assertIsInstance(mag.eq, float)

                # Imprimir resumen general
        print("\n=== RESUMEN PROBLEMA ===")
        print(f"Precio inicial: bid={problema.precio_inicial.bid} ask={problema.precio_inicial.ask}")
        print("Precios acierto/fallo:")
        for k, (pa, pf) in enumerate(zip(problema.precios_acierto, problema.precios_fallo), start=1):
            print(f"  k={k}: acierto bid={pa.bid} ask={pa.ask}  |  fallo bid={pf.bid} ask={pf.ask}")

        print("\n=== MAGNITUDES (por nodo) ===")
        # Ordenar por k y escenario para salida consistente
        keys = sorted(resultado.magnitudes.keys())
        for k, s in keys:
            mag = resultado.magnitudes[(k, s)]
            eq_close_val = mag.eq_close
            print(f" Nodo (k={k}, s='{s}') -> PL={mag.pl:.2f}, BN={mag.bn:.2f}, EQ={mag.eq:.2f}, EQ_on_close={eq_close_val}")

        print("\n=== POSICIONES (detallado) ===")
        if not resultado.posiciones:
            print("  (sin posiciones)")
        for p in resultado.posiciones:
            print(f" Posición: tipo={p.tipo}, apertura_k={p.instante_apertura}, escenario={p.escenario_apertura}, precio_ap={p.precio_apertura}, lots={p.lotes_apertura:.4f}")
            if p.cierres:
                print("  Cierres:")
                for c in p.cierres:
                    print(f"   - instante={c.instante}, escenario={c.escenario}, precio_cierre={c.precio_cierre}, lots={c.lotes:.4f}")
            else:
                print("  (sin cierres)")

if __name__ == "__main__":
    unittest.main(verbosity=2)
