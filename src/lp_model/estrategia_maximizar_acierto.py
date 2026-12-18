from typing import List

from ortools.linear_solver import pywraplp

from lp_model.solver_estrategia import SolverEstrategia


class EstrategiaMaximizarAcierto(SolverEstrategia):
    """
    Estrategia: maximizar la suma ponderada de equities en acierto,
    garantizando un suelo en los equities de fallo.

    Restricciones (Tarea 5)
    -----------------------
    · EQ(k,'f') >= trayectoria[k-1]   para k=1..N   (piso en fallo)
    · EQ(0)     >= trayectoria[0]      si hay posiciones pasadas.
      La trayectoria actúa como suelo de protección en fallo.
      Debe ser una trayectoria de fallo (TrayectoriaFallo).

    Objetivo (Tarea 6)
    ------------------
    Maximizar  Σ w(k) · EQ(k,'a')   con w(k) = N - k + 1

    Los pesos decrecientes priorizan el corto plazo: k=1 tiene peso N
    (máximo) y k=N tiene peso 1 (mínimo). Coherente con la filosofía
    MPC rolling, donde solo la decisión k=1 se ejecuta realmente.

    Trayectoria esperada
    --------------------
    escenario_trayectoria = 'f' → debe recibir una TrayectoriaFallo.
    """

    @property
    def escenario_trayectoria(self) -> str:
        return 'f'

    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:

        # ── TAREA 5.1: EQf
        # Suelo del fallo. EQf esta por encima de la trayectoria de fallo 
        #for k in range(1, N):
        #    lp.Add(EQ[(k, 'f')] >= trayectoria_fallo[k], f'trayectoria_EQ{k}f')

        # EQf crecientes
        for k in range(1, N):
            lp.Add(EQ[(k+1, 'f')] >= EQ[(k, 'f')], f'trayectoria_EQ{k}f')


        #if has_posiciones_pasadas:
        #    lp.Add(EQ[0] >= trayectoria[0], 'trayectoria_EQ0')

        # ── TAREA 5.2: EQa 
        # Suelo del acierto. EQa esta por encima de la trayectoria de acierto
        #for k in range(1, N):
        #    lp.Add(EQ[(k, 'a')] >= trayectoria_acierto[k], f'trayectoria_EQ{k}a')

        # EQa crecientes 
        for k in range(1, N):
            lp.Add(EQ[(k+1, 'a')] >= EQ[(k, 'a')], f'trayectoria_EQ{k}f')

        # ── TAREA 6: Suma de equities en acierto ────────────
        inf = lp.infinity()
        obj_var = lp.NumVar(-inf, inf, 'ObjetivoAcierto')

        # Suma ponderada, con más peso los primeros equities
        # lp.Add(
        #     obj_var == lp.Sum([(N - k + 1) * EQ[(k, 'a')] for k in range(1, N + 1)]),
        #     'objetivo_def',
        # )

        # Suma simple de equities en acierto, sin ponderar
        lp.Add(
            obj_var == lp.Sum([EQ[(k, 'a')] for k in range(1, N + 1)]),
            'objetivo_def',
        )

        # Equity final
        # lp.Add(
        #     obj_var == EQ[(N, 'a')],
        #     'objetivo_def_final',
        # )

        lp.Maximize(obj_var)

        return obj_var
