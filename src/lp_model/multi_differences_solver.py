from typing import List, Optional, Tuple, Dict
from lp_model.differences_solver import DifferencesSolver  ##, ModelContext
from lp_model.resultado import ProblemaSolver, ResultadoSolver
from lp_model.differences_solver_estrategias import SolverEstrategia


class MultiDifferencesSolver(DifferencesSolver):
    """
    Orquesta múltiples ejecuciones del modelo construido por DifferencesSolver.
    Reutiliza _build_model() para evitar duplicación. Permite estrategias
    multiobjetivo (epsilon, weighted, lexicographic, etc.) mediante ejecuciones
    sucesivas con distintas instancias de SolverEstrategia.
    """

    def solve(
        self,
        trayectoria: List[float],
        bn_acumulado: float = 0.0,
        estrategias: Optional[List[SolverEstrategia]] = None,
        selector: str = "pick_best_sum",  # simple selector por defecto
        verbose: bool = False,
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]:
        """
        Ejecuta el mismo modelo varias veces con las estrategias proporcionadas.
        - 'estrategias' lista de SolverEstrategia (cada una aplica restricciones/objetivo).
        - selector: política para elegir la solución final entre las ejecutadas.
        """
        if estrategias is None:
            estrategias = [self._estrategia]

        runs = []
        for estr in estrategias:
            # Construir contexto fresco para cada ejecución (modelo sin estrategia)
            ctx = self._build_model(trayectoria=trayectoria, bn_acumulado=bn_acumulado, verbose=verbose)

            # Aplicar la estrategia concreta
            objetivo_var = estr.aplicar(lp=ctx.lp, EQ=ctx.EQ, N=ctx.N, trayectoria=trayectoria,
                                       has_posiciones_pasadas=bool(self._posiciones_pasadas))

            status = ctx.lp.Solve()
            if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
                runs.append((estr, None))
                continue

            problema = ProblemaSolver(
                precio_inicial=self._precio_inicial,
                precios_acierto=tuple(self._precios_acierto),
                precios_fallo=tuple(self._precios_fallo),
                trayectoria=tuple(trayectoria),
                posiciones_pasadas=tuple(self._posiciones_pasadas),
            )

            resultado = self._construir_resultado(
                ctx.N, ctx.lp, objetivo_var,
                ctx.PL, ctx.BN, ctx.EQ,
                ctx.C0, ctx.V0, ctx.C, ctx.V, ctx.cC, ctx.cV,
                ctx.precio,
            )
            runs.append((estr, (problema, resultado)))

        # Selección simple: elegir la ejecución con mayor suma EQ(a)+EQ(f) promedio (ejemplo)
        best = None
        best_score = None
        for estr, pr in runs:
            if pr is None:
                continue
            problema, resultado = pr
            # Calcular métricas de interés (ejemplo: suma medias de eq en nodos 'a' y 'f')
            sum_eq = sum(v.eq for v in resultado.magnitudes.values())
            if best is None or sum_eq > best_score:
                best = pr
                best_score = sum_eq

        return best  # devuelve (ProblemaSolver, ResultadoSolver) o None