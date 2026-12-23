"""Estrategias de la familia DifferencesSolver.

Punto único de definición de SolverEstrategia y sus seis estrategias de
producción. ObjetivoEquity configura los modos de equity con suelo de fallo.
La reorganización conserva las firmas, fórmulas, comentarios y validaciones
existentes; no corrige defectos previos ni incluye estrategias de TripsSolver.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from enum import Enum
from math import isfinite
from numbers import Real
from typing import Dict, List, Optional

from ortools.linear_solver import pywraplp

__all__ = [
    'SolverEstrategia', 'EstrategiaCustom', 'EstrategiaMaximizarAcierto',
    'EstrategiaMaximinFallo', 'ObjetivoEquity',
    'EstrategiaMaximizarEquityConTrayectoriaFallo', 'EstrategiaMaxFallo', 'EstrategiaCustomKbyK',
]


class SolverEstrategia(ABC):
    """
    Abstracción de la parte variable del modelo LP:
    restricciones de trayectoria, función objetivo y variable objetivo.

    El solver genérico (DifferencesSolver) construye todas las variables
    y restricciones comunes (PL, BN, EQ, balances de lotes) y delega
    únicamente las TAREAS 5 y 6 a esta clase.

    Las dos trayectorias pueden ser None independientemente. La estrategia
    decide cuáles usa y comprueba su ausencia antes de utilizarlas: error
    explícito si son imprescindibles, omisión si su contrato las hace opcionales.
    No debe convertir ausencia en cero ni validar entradas que ignora.
    Los elementos None, si se admiten, conservan el contrato de esa estrategia.

    escenario_trayectoria es una declaración histórica de un solo escenario;
    no acredita el uso efectivo. uso_trayectorias describe únicamente el uso
    de las entradas recibidas, sin alterar restricciones ni función objetivo.
    """

    @property
    @abstractmethod
    def escenario_trayectoria(self) -> str:
        """
        Declaración histórica del escenario de referencia.

        No acredita que se use una entrada ni sustituye uso_trayectorias.

        Returns
        -------
        'a' si la trayectoria restringe EQ(k,'a').
        'f' si la trayectoria restringe EQ(k,'f').
        """
        pass

    @property
    def uso_trayectorias(self) -> Dict[str, str]:
        """Uso de las entradas en k=1..N tras aplicar la estrategia.

        'suelo' acredita EQ(k,s) >= T_s[k-1]; 'ignorada' conserva el dato
        recibido sin evaluarlo. Otras declaraciones se muestran sin juicio
        de cumplimiento. El valor por defecto no infiere nada de la clase
        ni de escenario_trayectoria y no añade métodos abstractos obligatorios.
        Una estrategia con uso dinámico puede devolver su decisión efectiva.
        """
        return {'a': 'desconocido', 'f': 'desconocido'}

    @staticmethod
    def restriccion_equities_fallo_crecientes(
        lp: pywraplp.Solver, EQ: dict, N: int,
    ) -> None:
        """Impone EQ(k,f) >= EQ(k-1,f) para k=2..N, sin incluir la raíz.

        Las clases derivadas deciden si llaman a este método. Con N=1
        no añade restricciones; se permite igualdad entre pasos.
        """
        for k in range(2, N + 1):
            lp.Add(EQ[(k, 'f')] >= EQ[(k - 1, 'f')],
                   f'equity_fallo_{k}_ge_{k - 1}')

    @abstractmethod
    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: Optional[List[float]],
        trayectoria_fallo: Optional[List[float]],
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
        trayectoria_acierto,
        trayectoria_fallo     : [tray_1, ..., tray_N] o None. La estrategia
                                decide su uso y valida antes de utilizarlas.
        has_posiciones_pasadas: True si existen posiciones abiertas en k=-1.

        Returns
        -------
        Variable LP cuyo valor óptimo es el objetivo de la estrategia.
        Se usa en ResultadoSolver.objetivo tras llamar a lp.Solve().
        """
        pass


class EstrategiaCustom(SolverEstrategia):
    """
    Estrategia para hacer tunning del modelo
    """

    @property
    def escenario_trayectoria(self) -> str:
        return 'f'

    @property
    def uso_trayectorias(self):
        # El suelo interno 1.0 no procede de las entradas del llamador.
        return {'a': 'ignorada', 'f': 'ignorada'}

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

    @property
    def uso_trayectorias(self):
        # Las restricciones actuales son de crecimiento, no pisos recibidos.
        return {'a': 'ignorada', 'f': 'ignorada'}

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


class ObjetivoEquity(Enum):
    """Forma de agregar los equities de acierto del horizonte."""

    FINAL = 'FINAL'
    SUMA = 'SUMA'
    SUMA_PONDERADA = 'SUMA_PONDERADA'


class EstrategiaMaximizarEquityConTrayectoriaFallo(SolverEstrategia):
    """Maximiza EQ de acierto sujeto a EQ(k,f) >= trayectoria_fallo[k-1].

    Los pisos se aplican a TODOS los instantes k=1..N. El objetivo puede
    ser EQ(N,a), su suma simple o su suma con pesos N,N-1,...,1.
    Se usan las unidades de EQ del modelo, sin normalización de pesos.

    Para k=2..N se exige EQ(k,a) >= EQ(k,f). En k=1 no se añade
    comparación entre ambos equities ni restricción de signo a EQ(k,a).

    No se utiliza trayectoria_acierto ni se añade un piso en la raíz.
    Tener posiciones anteriores no cambia estas reglas: su efecto ya
    está incorporado en las variables y restricciones del modelo base.
    """

    def __init__(self, objetivo: ObjetivoEquity):
        # La elección es obligatoria. No convertimos textos o números en
        # modos, para evitar ejecutar un objetivo distinto por accidente.
        if not isinstance(objetivo, ObjetivoEquity):
            raise ValueError('objetivo debe ser un miembro de ObjetivoEquity.')
        self._objetivo = objetivo

    @property
    def escenario_trayectoria(self) -> str:
        return 'f'

    @property
    def uso_trayectorias(self):
        return {'a': 'ignorada', 'f': 'suelo'}

    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:
        # Validamos todo antes de añadir variables o restricciones propias.
        # N cuenta instantes futuros; la raíz k=0 no pertenece al vector.
        if isinstance(N, bool) or not isinstance(N, int) or N < 1:
            raise ValueError('N debe ser un entero positivo.')
        if (not isinstance(trayectoria_fallo, Sequence)
                or isinstance(trayectoria_fallo, (str, bytes, bytearray))
                or len(trayectoria_fallo) != N):
            raise ValueError('trayectoria_fallo debe ser una secuencia de N valores.')

        pisos = []
        for valor in trayectoria_fallo:
            if isinstance(valor, bool) or not isinstance(valor, Real):
                raise ValueError('Cada piso de fallo debe ser un número real finito.')
            try:
                piso = float(valor)
            except OverflowError as exc:
                raise ValueError('Cada piso de fallo debe ser finito en el LP.') from exc
            if not isfinite(piso):
                raise ValueError('Cada piso de fallo debe ser un número real finito.')
            # OR-Tools usa coeficientes float. Creamos una copia local,
            # sin modificar la trayectoria que pertenece al consumidor.
            pisos.append(piso)

        # Se conserva un piso por nodo de fallo, incluido k=1.
        # range incluye N; k-1 traduce el instante al índice de la lista.
        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'f')] >= pisos[k - 1], f'trayectoria_EQ{k}f')

        # SPEC-006E: comparación en el mismo instante, solo desde k=2.
        # Para N=1 el rango está vacío; no se restringen la raíz ni EQ(1,a).
        for k in range(2, N + 1):
            lp.Add(EQ[(k, 'a')] >= EQ[(k, 'f')], f'equity_acierto_ge_fallo_{k}')

        # Cambiar de modalidad solo cambia esta expresión. Los pisos son
        # idénticos y no se exige crecimiento entre equities de ningún lado.
        if self._objetivo is ObjetivoEquity.FINAL:
            expresion = EQ[(N, 'a')]
        elif self._objetivo is ObjetivoEquity.SUMA:
            expresion = lp.Sum([EQ[(k, 'a')] for k in range(1, N + 1)])
        else:  # SUMA_PONDERADA: prioriza los primeros instantes, sin dividir.
            expresion = lp.Sum([
                (N - k + 1) * EQ[(k, 'a')] for k in range(1, N + 1)
            ])

        # La interfaz exige devolver una variable cuyo valor sea el objetivo.
        # La igualdad la liga a EQ; Maximize fija el sentido de optimización.
        inf = lp.infinity()
        objetivo_var = lp.NumVar(-inf, inf, 'ObjetivoAcierto')
        lp.Add(objetivo_var == expresion, 'objetivo_def')
        lp.Maximize(objetivo_var)
        return objetivo_var


class EstrategiaMaxFallo(SolverEstrategia):
    """Exige un suelo de acierto y maximiza sum((N-k+1)*EQ(k,f)).

    R01: EQ(k,a) >= Ta[k-1], k=1..N. Ta es obligatoria.
    R02: EQ(k,a) >= EQ(k,f), k=2..N, excluyendo k=1 y la raíz.
    O01: maximizar la suma de EQ de fallo con pesos N,N-1,...,1.

    Tf se ignora, incluido None. No añade monotonía, positividad, suelos
    en raíz ni cambios de reglas por operaciones anteriores: estas siguen
    afectando a las ecuaciones y balances del modelo común.
    La formulación no establece una pérdida máxima ni garantiza beneficio.
    """

    @property
    def escenario_trayectoria(self) -> str:
        return 'a'

    @property
    def uso_trayectorias(self):
        return {'a': 'suelo', 'f': 'ignorada'}

    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: Optional[List[float]],
        trayectoria_fallo: Optional[List[float]],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:
        # Validamos toda Ta antes de añadir filas o variables propias para
        # que una entrada inválida no deje una formulación parcial.
        if isinstance(N, bool) or not isinstance(N, int) or N < 1:
            raise ValueError('N debe ser un entero positivo.')
        if trayectoria_acierto is None:
            raise ValueError('trayectoria_acierto es obligatoria; no puede ser None.')
        if (not isinstance(trayectoria_acierto, Sequence)
                or isinstance(trayectoria_acierto, (str, bytes, bytearray))
                or len(trayectoria_acierto) != N):
            raise ValueError('trayectoria_acierto debe ser una secuencia de N valores.')

        pisos = []
        for valor in trayectoria_acierto:
            if isinstance(valor, bool) or not isinstance(valor, Real):
                raise ValueError('Cada piso de acierto debe ser un número real finito.')
            try:
                piso = float(valor)
            except OverflowError as exc:
                raise ValueError('Cada piso de acierto debe ser finito en el LP.') from exc
            if not isfinite(piso):
                raise ValueError('Cada piso de acierto debe ser un número real finito.')
            pisos.append(piso)

        # R01: cada nodo de acierto debe alcanzar el suelo recibido. k=1
        # usa Ta[0] y k=N usa Ta[N-1]; no se añade restricción sobre EQ[0].
        for k in range(1, N + 1):
            lp.Add(EQ[(k, 'a')] >= pisos[k - 1], f'trayectoria_EQ{k}a')

        # R02: desde k=2, el equity de acierto no puede ser inferior al de
        # fallo del mismo instante. Para N=1 no se añade esta comparación.
        for k in range(2, N + 1):
            lp.Add(EQ[(k, 'a')] >= EQ[(k, 'f')], f'equity_acierto_ge_fallo_{k}')

        # O01: pesos N,N-1,...,1 dan más importancia al fallo cercano.
        # No son probabilidades ni se normalizan; Tf no se lee ni valida.
        expresion = lp.Sum([
            (N - k + 1) * EQ[(k, 'f')] for k in range(1, N + 1)
        ])

        # Definición del objetivo: la variable libre conserva el valor y
        # signo de la suma ponderada; aplicar la devuelve al solver.
        inf = lp.infinity()
        objetivo = lp.NumVar(-inf, inf, 'ObjetivoFallo')
        lp.Add(objetivo == expresion, 'objetivo_fallo_def')
        lp.Maximize(objetivo)
        return objetivo


class EstrategiaCustomKbyK(SolverEstrategia):
    """Maximiza EQ(1,f), con suelos opcionales de acierto y fallo.

    Es una estrategia de prueba para tunning del modelo. 

    R01: EQ(k,a) >= EQ(k,f), k=2..N, excluyendo k=1 y raíz.
    R02: EQ(k,a) >= Ta[k-1], k=1..N, solo si Ta no es None.
    R03: EQ(k,f) >= Tf[k-1], k=1..N, solo si Tf no es None.
    R04: EQ(k,f) >= EQ(k-1,f), k=2..N, mediante el método de la base.
    R05: EQ(k,a) >= [-50, 0, 0, 0, 0][k-1], k=1..min(N,5).
    O01: maximizar únicamente EQ(1,f), sin pesos ni desempates.

    Las trayectorias presentes deben contener N reales finitos, en las
    unidades existentes de equity. None omite su suelo; cero lo impone.
    No modifica las entradas ni las reglas por operaciones anteriores.
    """

    def __init__(self):
        # Solo metadatos: nunca retenemos variables ni expresiones de un LP.
        self._uso = {'a': 'ignorada', 'f': 'ignorada'}

    @property
    def escenario_trayectoria(self) -> str:
        # Referencia histórica de escenario único; uso_trayectorias acredita ambos.
        return 'f'

    @property
    def uso_trayectorias(self):
        """Suelos usados en la última aplicación válida; copia independiente."""
        return dict(self._uso)

    @staticmethod
    def _pisos(trayectoria, N, nombre):
        if trayectoria is None:
            return None
        if (not isinstance(trayectoria, Sequence)
                or isinstance(trayectoria, (str, bytes, bytearray))
                or len(trayectoria) != N):
            raise ValueError(f'{nombre} debe ser una secuencia de N valores o None.')
        pisos = []
        for valor in trayectoria:
            if isinstance(valor, bool) or not isinstance(valor, Real):
                raise ValueError(f'Cada piso de {nombre} debe ser un real finito.')
            try:
                piso = float(valor)
            except OverflowError as exc:
                raise ValueError(f'Cada piso de {nombre} debe ser finito en el LP.') from exc
            if not isfinite(piso):
                raise ValueError(f'Cada piso de {nombre} debe ser un real finito.')
            pisos.append(piso)
        return pisos

    def aplicar(
        self,
        lp: pywraplp.Solver,
        EQ: dict,
        N: int,
        trayectoria_acierto: Optional[List[float]],
        trayectoria_fallo: Optional[List[float]],
        has_posiciones_pasadas: bool,
    ) -> pywraplp.Variable:
        """Añade R01..R05 y devuelve la variable ligada al objetivo O01.

        Valida ambas trayectorias antes de modificar el LP o los metadatos.
        has_posiciones_pasadas no cambia las restricciones particulares.
        """
        if isinstance(N, bool) or not isinstance(N, int) or N < 1:
            raise ValueError('N debe ser un entero positivo.')
        ta = self._pisos(trayectoria_acierto, N, 'trayectoria_acierto')
        tf = self._pisos(trayectoria_fallo, N, 'trayectoria_fallo')

        # R01: EQ acierto por encima de EQ fallo
        #for k in range(2, N + 1):
        #    lp.Add(EQ[(k, 'a')] >= EQ[(k, 'f')], f'equity_acierto_ge_fallo_{k}')

        # R02: Ta presente impone todos sus suelos, incluidos k=1 y k=N.
        if ta is not None:
            for k, piso in enumerate(ta, 1):
                lp.Add(EQ[(k, 'a')] >= piso, f'trayectoria_EQ{k}a')

        # R03: Tf es independiente de Ta; None omite solo estos suelos.
        if tf is not None:
            for k, piso in enumerate(tf, 1):
                lp.Add(EQ[(k, 'f')] >= piso, f'trayectoria_EQ{k}f')

        # R04: equities de fallo no decrecientes entre k=1 y k=N.
        #self.restriccion_equities_fallo_crecientes(lp, EQ, N)

        # Para obligar a operar
        #lp.Add(EQ[(2, 'a')] >= 1.0, f'limite_EQ2a')
        #lp.Add(EQ[(3, 'a')] >= 1.5, f'limite_EQ3a')
        #lp.Add(EQ[(4, 'a')] >= 2.0, f'limite_EQ4a')
        #lp.Add(EQ[(5, 'a')] >= 2.5, f'limite_EQ5a')

        lp.Add(EQ[(1, 'f')] >= -1.12, f'limite_EQ1f')
        lp.Add(EQ[(2, 'f')] >= -0.24, f'limite_EQ2f')
        lp.Add(EQ[(3, 'f')] >= 0.0, f'limite_EQ3f')
        lp.Add(EQ[(4, 'f')] >= 0.0, f'limite_EQ4f')
        lp.Add(EQ[(5, 'f')] >= 0.0, f'limite_EQ5f')

        
        # O01: solo el fallo de k=1; ningún otro equity pondera ni desempata.
        inf = lp.infinity()
        objetivo = lp.NumVar(-inf, inf, 'ObjetivoFalloInicial')
        lp.Add(objetivo == EQ[(2, 'a')] + EQ[(2, 'a')] + EQ[(2, 'a')] + EQ[(3, 'a')] + EQ[(4, 'a')] + EQ[(5, 'a')] + 
               EQ[(1, 'f')] + EQ[(2, 'f')] + EQ[(3, 'f')] + EQ[(4, 'f')] + EQ[(5, 'f')],  
               'objetivo_fallo_def')
        lp.Maximize(objetivo)
        self._uso = {'a': 'suelo' if ta is not None else 'ignorada',
                     'f': 'suelo' if tf is not None else 'ignorada'}
        return objetivo
