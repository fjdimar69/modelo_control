from typing import List

from ortools.linear_solver import pywraplp

from lp_model.solver_estrategia import SolverEstrategia


class EstrategiaCustom(SolverEstrategia):
    """
    Estrategia para hacer tunning del modelo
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

        #if has_posiciones_pasadas:
        #    lp.Add(EQ[0] >= trayectoria[0], 'trayectoria_EQ0')

        # ── TAREA 5: EQ y trayectorias ─────────────────
       
        # 5.1) EQa crecientes (incluye salto k=0 -> k=1)
        step = 1.0
        lp.Add(EQ[(1, 'a')] >= EQ[0], 'eqa_inc_0_1')
        for k in range(1, N):
            lp.Add(EQ[(k + 1, 'a')] - EQ[(k, 'a')] >= step, f'eqa_inc_{k}_{k+1}')

        # 5.2) EQa por encima de trayectoria_acierto (k=1..N)
        trayectoria_acierto = [1.0 for x in range(1,N+1)]  # Asegura que los valores estén entre 0 y 1
        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'a')] >= trayectoria_acierto[k - 1], f'eqa_tray_{k}')

        # 5.3) EQf crecientes (incluye salto k=0 -> k=1)
        #lp.Add(EQ[(1, 'f')] >= EQ[0], 'eqf_inc_0_1')
        for k in range(1, N):
            lp.Add(EQ[(k + 1, 'f')] >= EQ[(k, 'f')], f'eqf_inc_{k}_{k+1}')

        # 5.4) EQf por encima de trayectoria_fallo (k=1..N)
        #for k in range(1, N + 1):
        #    lp.Add(EQ[(k, 'f')] >= trayectoria_fallo[k - 1], f'eqf_tray_{k}')       
        

        ###################################################
        ### Crecimiento fuerte de EQf en prmeros pasos (k=1..3) para evitar que EQf se quede estancado

        # Prefijo donde se exige crecimiento "fuerte" de EQf
        Kf = min(3, N)
        step_f = 0.5

        # (Opcional) incluir salto desde k=0
        #lp.Add(EQ[(1, 'f')] >= EQ[0], 'eqf_inc_0_1')

        # Crecimiento fuerte en primeros instantes
        #for k in range(1, Kf):
        #    lp.Add(EQ[(k + 1, 'f')] - EQ[(k, 'f')] >= step_f, f'eqf_inc_step_{k}_{k+1}')

        # Resto del horizonte: no decreciente
        #for k in range(Kf, N):
        #    lp.Add(EQ[(k + 1, 'f')] >= EQ[(k, 'f')], f'eqf_inc_{k}_{k+1}')

        #=================================================================
        # SE PUEDE LIMITAR EQf[1] a un valor =============================
        #piso_eqf_k1 = -5.0  # antes -11.20
        #lp.Add(EQ[(1, 'f')] >= piso_eqf_k1, 'eqf_k1_floor')
        #=================================================================


        ##################################################

        # 5.5) EQa encima de EQf
        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'a')] >= EQ[(k, 'f')], f'eqa_mayor_eqf_{k}')


        # ── TAREA 6: Funcion objetivo ────────────
        inf = lp.infinity()
        obj_var = lp.NumVar(-inf, inf, 'ObjetivoAcierto')

        # Suma ponderada, con más peso los primeros equities
        # lp.Add(
        #     obj_var == lp.Sum([(N - k + 1) * EQ[(k, 'a')] for k in range(1, N + 1)]),
        #     'objetivo_def',
        # )

        # Suma simple de equities en acierto, sin ponderar
        # lp.Add(
        #     obj_var == lp.Sum([EQ[(k, 'a')] for k in range(1, N + 1)]),
        #     'objetivo_def',
        # )

        # Equity acierto final
        # lp.Add(
        #     obj_var == EQ[(N, 'a')],
        #     'objetivo_def_final',
        # )

        # Equity fallo inicial =====>>>>>   LA SOLUCIÓN ES NO INVERTIR ====
        # lp.Add(
        #     obj_var == EQ[(1, 'f')],
        #     'objetivo_def_final',
        # )

        # Maximizar EQ fallo en k1 o k2
        # lp.Add(
        #     obj_var == EQ[(2, 'f')],  # k=1
        #     'objetivo_def_final',
        # )

        # Suma simple de equities en FALLO, sin ponderar
        lp.Add(
            obj_var == lp.Sum([EQ[(k, 'f')] for k in range(1, N + 1)]),
            'objetivo_def',
        )

        lp.Maximize(obj_var)

        return obj_var
