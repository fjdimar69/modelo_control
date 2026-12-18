from typing import List

from ortools.linear_solver import pywraplp

from lp_model.solver_estrategia import SolverEstrategia


class EstrategiaMaximinFallo(SolverEstrategia):
    """
    Estrategia MPC original.

    Restricciones (Tarea 5)
    -----------------------
    · EQ(k,'a') >= trayectoria[k]   para k=1..N   (piso en acierto)

    Objetivo (Tarea 6)
    ------------------
    Maximizar Riesgo  (maximin sobre los equities de fallo).
    · EQ(k,'f') >= Riesgo           para k=1..N
    · EQ(0)     >= Riesgo           si hay posiciones pasadas

    Trayectoria esperada
    --------------------
    escenario_trayectoria = 'a' → debe recibir una TrayectoriaAcierto.
    """

    @property
    def escenario_trayectoria(self) -> str:
        return 'a'

    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:
        # ── TAREA 5: Trayectoria en acierto ──────────────────────────
        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'a')] >= trayectoria[k - 1], f'trayectoria_EQ{k}a')

        # ── TAREA 6: Variable Riesgo y restricciones maximin ─────────
        inf = lp.infinity()
        riesgo = lp.NumVar(-inf, inf, 'Riesgo')

        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'f')] >= riesgo, f'riesgo_EQ{k}f')

        if has_posiciones_pasadas:
            lp.Add(EQ[0] >= riesgo, 'riesgo_EQ0')

        lp.Maximize(riesgo)

        return riesgo
