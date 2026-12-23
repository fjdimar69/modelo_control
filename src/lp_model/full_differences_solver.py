from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple

from ortools.linear_solver import pywraplp

from .differences_solver import DifferencesSolver, ModelContext
from .resultado import ProblemaSolver, ResultadoSolver


@dataclass
class FullModelContext(ModelContext):
    """Modelo común ampliado con las variables de medida EquityOnClose."""

    EQC: Dict[Tuple[int, str], pywraplp.Variable]


class FullDifferencesSolver(DifferencesSolver):
    """DifferencesSolver con EQC dentro del modelo, sin objetivo adicional.

    EQC se define solo en aciertos: excluye el PL de las nuevas aperturas
    del propio nodo. Sus igualdades no imponen una liquidación real ni
    limitan las variables comunes. Las estrategias reciben la misma API
    de dos trayectorias que en DifferencesSolver.
    """

    def _build_model(self, bn_acumulado: float, verbose: bool) -> FullModelContext:
        ctx = super()._build_model(bn_acumulado=bn_acumulado, verbose=verbose)
        inf = ctx.lp.infinity()
        EQC = {}
        for k in range(1, ctx.N + 1):
            key = (k, 'a')
            EQC[key] = ctx.lp.NumVar(-inf, inf, f'EQC{k}a')
            precio = ctx.precio(k, 'a')
            pl_nuevo = ctx.C[key].pl(precio) + ctx.V[key].pl(precio)
            ctx.lp.Add(EQC[key] == ctx.EQ[key] - pl_nuevo, f'EQC{k}a_def')

        return FullModelContext(**vars(ctx), EQC=EQC)

    def solve(
        self,
        trayectoria_acierto: Optional[List[float]],
        trayectoria_fallo: Optional[List[float]],
        bn_acumulado: float = 0.0,
        verbose: bool = False,
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver]]:
        # La coordinación conserva el contrato de la base; construcción y
        # extracción comunes se reutilizan sin modificar DifferencesSolver.
        ctx = self._build_model(bn_acumulado=bn_acumulado, verbose=verbose)
        objetivo_var = self._estrategia.aplicar(
            lp=ctx.lp,
            EQ=ctx.EQ,
            N=ctx.N,
            trayectoria_acierto=trayectoria_acierto,
            trayectoria_fallo=trayectoria_fallo,
            has_posiciones_pasadas=bool(self._posiciones_pasadas),
        )

        status = ctx.lp.Solve()
        if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return None

        problema = ProblemaSolver(
            precio_inicial=self._precio_inicial,
            precios_acierto=tuple(self._precios_acierto),
            precios_fallo=tuple(self._precios_fallo),
            trayectoria_acierto=None if trayectoria_acierto is None else tuple(trayectoria_acierto),
            trayectoria_fallo=None if trayectoria_fallo is None else tuple(trayectoria_fallo),
            posiciones_pasadas=tuple(self._posiciones_pasadas),
            uso_trayectorias=dict(self._estrategia.uso_trayectorias),
        )
        resultado = self._construir_resultado(
            ctx.N, ctx.lp, objetivo_var,
            ctx.PL, ctx.BN, ctx.EQ,
            ctx.C0, ctx.V0, ctx.C, ctx.V, ctx.cC, ctx.cV,
            ctx.precio,
        )
        magnitudes = {
            key: replace(mag, eq_close=self._r(ctx.EQC[key].solution_value()))
            if key in ctx.EQC else mag
            for key, mag in resultado.magnitudes.items()
        }
        return problema, replace(resultado, magnitudes=magnitudes)
