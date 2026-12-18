from abc import ABC, abstractmethod
from typing import List

from ortools.linear_solver import pywraplp


class SolverEstrategia(ABC):
    """
    Abstracción de la parte variable del modelo LP:
    restricciones de trayectoria, función objetivo y variable objetivo.

    El solver genérico (DifferencesSolver) construye todas las variables
    y restricciones comunes (PL, BN, EQ, balances de lotes) y delega
    únicamente las TAREAS 5 y 6 a esta clase.

    Cada implementación declara en escenario_trayectoria a qué escenario
    ('a' o 'f') aplica su restricción de piso. ControladorMPC valida en
    construcción que la trayectoria inyectada sea compatible.

    Implementaciones
    ----------------
    EstrategiaMaximinFallo     : piso sobre acierto, maximiza mínimo en fallo.
    EstrategiaMaximizarAcierto : piso sobre fallo,   maximiza suma en acierto.
    """

    @property
    @abstractmethod
    def escenario_trayectoria(self) -> str:
        """
        Escenario al que aplica la restricción de piso de la trayectoria.

        Returns
        -------
        'a' si la trayectoria restringe EQ(k,'a').
        'f' si la trayectoria restringe EQ(k,'f').
        """
        pass

    @abstractmethod
    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:
        """
        Añade al modelo LP las restricciones específicas de la estrategia
        y fija la función objetivo.

        Parameters
        ----------
        lp                    : Solver OR-Tools ya construido con variables
                                comunes (PL, BN, EQ, balances).
        EQ                    : Diccionario de variables de equity:
                                {0: var_EQ0, (k, s): var_EQks}.
        N                     : Número de instantes del horizonte.
        trayectoria           : [tray_1, ..., tray_N] — valores de piso.
                                Su semántica (acierto o fallo) la define
                                escenario_trayectoria.
        has_posiciones_pasadas: True si existen posiciones abiertas en k=-1.

        Returns
        -------
        Variable LP cuyo valor óptimo es el objetivo de la estrategia.
        Se usa en ResultadoSolver.objetivo tras llamar a lp.Solve().
        """
        pass
