import datetime
from copy import deepcopy
from decimal import Decimal
from enum import Enum
from math import isfinite

from typing import List, Optional, Tuple

from drawing.forex_drawing import ForexDrawing
from drawing.predictor_drawing import PredictorDrawing
from lp_model.differences_solver import DifferencesSolver
from lp_model.resultado import ProblemaSolver, ResultadoSolver
from lp_model.differences_solver_estrategias import SolverEstrategia
from common import Candle
from market.buy import Buy
from market.market import Market
from mcpa.adaptador_lp import AdaptadorLP
from mcpa.estado import EstadoControlador, OperacionEjecutada, Price
from ortools.linear_solver import pywraplp
from predict_ia.predictor_base import PredictorBase
from mcpa.trayectoria_base import CalculadorTrayectoriaBase


class ControladorMPC:
    """
    Orquesta los tres componentes del controlador MPC adaptativo:
    predictor de precios, calculador de trayectoria y modelo LP.

    El controlador es dueño del Market: lo crea internamente y lo
    gestiona durante toda la sesión (backtest o live).

    Responsabilidades
    -----------------
    - Crear y gestionar el Market.
    - Es el dueño único de n_horizonte.
    - Lee magnitudes del Market y construye el EstadoControlador.
    - Calcula precios_acierto, precios_fallo y trayectoria.
    - Resuelve el modelo LP.
    - Aplica las decisiones k=0 sobre el Market.

    La fórmula de simetría del fallo es:
        P(k,f).bid = 2 * P(k-1,a).bid - P(k,a).bid

    Compatibilidad trayectoria ↔ estrategia
    ----------------------------------------
    La trayectoria pasada debe ser compatible con la estrategia activa:
        EstrategiaMaximinFallo     → TrayectoriaAcierto  (escenario='a')
        EstrategiaMaximizarAcierto → TrayectoriaFallo    (escenario='f')

    Esta compatibilidad es responsabilidad del llamador; el controlador
    no la valida para permitir combinaciones experimentales deliberadas.

    Parameters
    ----------
    predictor             : Implementación de PredictorBase.
    calculador_trayectoria: Implementación de CalculadorTrayectoriaBase.
    n_horizonte           : Número de instantes futuros a predecir y optimizar.
    spread                : Spread del instrumento.
    estrategia            : Implementación de SolverEstrategia.
    pip_size              : Tamaño del pip.
    lots_max              : Lotes máximos por posición.
    solver_name           : Solver OR-Tools ('SCIP' por defecto).
    """

    def __init__(
        self,
        predictor: PredictorBase,
        calculador_trayectoria_acierto: Optional[CalculadorTrayectoriaBase],
        calculador_trayectoria_fallo: Optional[CalculadorTrayectoriaBase],
        n_horizonte: int,
        spread: Decimal,
        estrategia: SolverEstrategia,
        pip_size: Decimal = Decimal('0.00001'),
        lots_max: float = 0.1,
        solver_name: str = 'SCIP',
        *,
        debug: bool = False,
    ):
        self._predictor = predictor
        self._trayectoria_acierto = calculador_trayectoria_acierto
        self._trayectoria_fallo = calculador_trayectoria_fallo
        self._n_horizonte = n_horizonte
        self._spread = spread
        self._estrategia = estrategia
        self._pip_size = pip_size
        self._lots_max = lots_max
        self._solver_name = solver_name
        self._market = Market()
        self._estados: List[EstadoControlador] = []
        self._ultimo_estado: Optional[EstadoControlador] = None
        self._intentos: List[EstadoControlador] = []
        self._candles: List[Candle] = []
        self._debug = debug


    def set_candles(self, candles: List[Candle]):
        """
        Inicializa el Market con una lista de velas históricas.
        El controlador conoce las velas, pero no las genera ni las modifica; solo las pasa al Market.
        Puede usar las velas futuras en cada instante solo para depuración y análisis
        Solo se conocen las velas para backtest; en live trading no se conocen velas futuras.


        Parameters
        ----------
        candles : Lista de velas históricas.
        """
        self._candles =candles


    # ------------------------------------------------------------------
    # Acceso al mercado
    # ------------------------------------------------------------------

    @property
    def market(self) -> Market:
        """Market gestionado por el controlador."""
        return self._market

    # ------------------------------------------------------------------
    # Acceso al historial de estados
    # ------------------------------------------------------------------

    @property
    def estados(self) -> List[EstadoControlador]:
        """Lista de todos los EstadoControlador registrados, uno por ciclo ejecutado."""
        return self._estados

    @property
    def intentos(self) -> List[EstadoControlador]:
        """Todos los ciclos nominales, incluidos infactibles y errores."""
        return list(self._intentos)

    @property
    def ultimo_estado(self) -> Optional[EstadoControlador]:
        """Último EstadoControlador registrado."""
        return self._ultimo_estado

    # ------------------------------------------------------------------
    # Ejecución principal
    # ------------------------------------------------------------------

    def ejecutar(
        self,
        instante: int,
        precio_actual: Price,
        timestamp: datetime,
        historial: List[Candle],
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver, EstadoControlador]]:
        """Reoptimiza con el estado real y ejecuta exclusivamente k=0.

        Se conserva el retorno previo: tupla si se aplica una solución, None
        si no existe. Todos los intentos quedan capturados por separado.
        INFEASIBLE/None: sin operaciones nuevas y continuar. Otros estados
        de fallo y excepciones: capturar lo ocurrido y propagar el error.
        """
        estado = EstadoControlador(
            instante=instante, precio_actual=precio_actual, historial=historial,
            posiciones_abiertas=self._market.positions_open,
            indice_logico=len(self._intentos), timestamp=timestamp,
            configuracion=self._configuracion_debug(),
        )
        anterior = self._intentos[-1] if self._intentos else None
        if anterior is not None:
            estado.instante_anterior = anterior.instante
            # Solo el sucesor inmediato observa k=1; no se usa el signo de PL.
            if instante == anterior.instante + 1 and anterior.precios_acierto:
                if precio_actual.bid == anterior.precios_acierto[0].bid:
                    estado.rama_anterior_observada = 'a'
                elif anterior.precios_fallo and precio_actual.bid == anterior.precios_fallo[0].bid:
                    estado.rama_anterior_observada = 'f'
        self._intentos.append(estado)
        solver = None
        bn_inicial = self._market.bn_acumulado
        try:
            estado.fase = 'valoracion'
            mag = self._market.magnitudes(precio_actual)
            estado.pl_antes_operar = mag.pl
            estado.eq_antes_operar = mag.eq
            estado.bn_acumulado_antes = mag.bn_acumulado

            estado.fase = 'prediccion'
            precios_acierto = self._predictor.predecir(historial, precio_actual, self._n_horizonte)
            precios_fallo = self._calcular_fallo(precio_actual, precios_acierto)
            estado.precios_acierto = deepcopy(precios_acierto)
            estado.precios_fallo = deepcopy(precios_fallo)

            estado.fase = 'trayectorias'
            trayectorias = []
            for calculador in (self._trayectoria_acierto, self._trayectoria_fallo):
                trayectoria = None if calculador is None else calculador.calcular(
                    mag.eq, instante, self._n_horizonte,
                    precios_acierto=precios_acierto, precios_fallo=precios_fallo,
                    precio_actual=precio_actual, open_trades=self._market.positions_open,
                )
                trayectorias.append(trayectoria)
            ta, tf = trayectorias
            estado.trayectoria_acierto = deepcopy(ta)
            estado.trayectoria_fallo = deepcopy(tf)

            estado.fase = 'adaptacion'
            pas = AdaptadorLP.traducir(self._market.positions_open)
            tickets = [t for t, _ in pas]
            solver = DifferencesSolver(
                spread=self._spread, estrategia=self._estrategia,
                solver_name=self._solver_name, lots_max=self._lots_max, pip_size=self._pip_size,
            )
            solver.set_precio_inicial(precio_actual)
            solver.set_precios(precios_acierto, precios_fallo)
            solver.add_posiciones_pasadas([p for _, p in pas])

            estado.fase = 'resolucion'
            resultado = solver.solve(
                trayectoria_acierto=ta, trayectoria_fallo=tf,
                bn_acumulado=mag.bn_acumulado, verbose=self._debug,
            )
            estado.status_solver = solver.ultimo_status
            estado.problema = solver.ultimo_problema
            if resultado is None:
                estado.fase = 'sin_solucion'
                estado.motivo = ('INFEASIBLE' if estado.status_solver == pywraplp.Solver.INFEASIBLE
                                 else f'Sin solución utilizable; status={estado.status_solver}')
                if estado.status_solver not in (None, pywraplp.Solver.INFEASIBLE):
                    raise RuntimeError(estado.motivo)
                return None

            problema, res = resultado
            estado.problema, estado.resultado = problema, res
            estado.motivo = ('OPTIMAL' if estado.status_solver == pywraplp.Solver.OPTIMAL
                             else 'FEASIBLE' if estado.status_solver == pywraplp.Solver.FEASIBLE
                             else f'Solución del proveedor; status={estado.status_solver}')
            estado.eq_acierto_k1 = res.eq(1, 'a')
            estado.eq_fallo_k1 = res.eq(1, 'f')

            # La captura anterior a k=0 siempre existe, incluso sin dibujar.
            # Los futuros observados solo entran aquí, en la vista opcional.
            if self._debug:
                estado.fase = 'visualizacion'
                PredictorDrawing().draw(
                    historial=estado.historial, precio_actual=estado.precio_actual,
                    precios_acierto=estado.precios_acierto,
                    precios_reales=self._candles[instante + 1:instante + 1 + self._n_horizonte],
                    instante=instante,
                )
                ForexDrawing().draw(problema, res, titulo=f'Instante i={instante} — Solver y posiciones')

            estado.fase = 'aplicacion'
            self._aplicar_decisiones_k0(res, tickets, precio_actual, timestamp, estado.operaciones)
            estado.fase = 'valoracion_posterior'
        except Exception as exc:
            # Registrar y volver a lanzar: no ocultar entradas inválidas,
            # errores del backend ni una aplicación solo parcialmente realizada.
            estado.error = f'{type(exc).__name__}: {exc}'
            estado.motivo = f'Error en {estado.fase}'
            estado.fase = 'error'
            if solver is not None:
                estado.status_solver = solver.ultimo_status
                estado.problema = estado.problema or solver.ultimo_problema
            raise
        finally:
            estado.bn_al_cerrar = self._market.bn_acumulado - bn_inicial
            estado.bn_acumulado_despues = float(self._market.bn_acumulado)
            estado.posiciones_despues = deepcopy(self._market.positions_open)
            try:
                mag_despues = self._market.magnitudes(precio_actual)
                estado.pl_despues_operar = mag_despues.pl
                estado.eq_despues_operar = mag_despues.eq
            except Exception as exc:
                detalle = f'{type(exc).__name__}: {exc}'
                estado.error = (f'{estado.error}; valoración posterior: {detalle}'
                                if estado.error else detalle)
                estado.motivo = 'Error en valoracion_posterior'
                estado.fase = 'error'
                raise

        # Solo una aplicación y valoración completas pertenecen a estados.
        estado.fase = 'ejecutado'
        self._estados.append(estado)
        self._ultimo_estado = estado
        return problema, res, estado

    def _configuracion_debug(self) -> dict:
        def parametros(objeto):
            if objeto is None:
                return None
            valores = {}
            for nombre, valor in vars(objeto).items():
                if isinstance(valor, Enum):
                    valores[nombre] = valor.name
                elif isinstance(valor, (str, int, float, Decimal, bool, type(None))):
                    valores[nombre] = valor
                elif isinstance(valor, tuple) and all(isinstance(v, str) for v in valor):
                    valores[nombre] = valor
            return {'clase': type(objeto).__name__, 'parametros': valores}
        return {
            'predictor': parametros(self._predictor), 'estrategia': parametros(self._estrategia),
            'trayectoria_acierto': parametros(self._trayectoria_acierto),
            'trayectoria_fallo': parametros(self._trayectoria_fallo),
            'n_horizonte': self._n_horizonte, 'spread': self._spread,
            'lots_max': self._lots_max, 'pip_size': self._pip_size, 'solver': self._solver_name,
        }

    # ------------------------------------------------------------------
    # Helpers privados
    # ------------------------------------------------------------------

    def _calcular_fallo(
        self,
        precio_actual: Price,
        precios_acierto: List[Price],
    ) -> List[Price]:
        """
        Calcula los precios de fallo por simetría respecto al nodo previo.
            P(k,f).bid = 2 * P(k-1,a).bid - P(k,a).bid
        """
        spread = self._spread
        resultado = []
        p_prev_bid = precio_actual.bid
        for pa in precios_acierto:
            bid_f = 2 * p_prev_bid - pa.bid
            resultado.append(Price(bid=bid_f, ask=bid_f + spread))
            p_prev_bid = pa.bid
        return resultado

    def _aplicar_decisiones_k0(
        self, resultado: ResultadoSolver, tickets: List[int], precio: Price,
        timestamp, operaciones: Optional[List[OperacionEjecutada]] = None,
    ) -> Decimal:
        """Valida todo k=0 antes de mutar Market y registra solo efectos reales.

        El DTO no tiene ticket: las previas conservan el orden del adaptador
        y del solver. Se comprueba cantidad, lado y apertura de cada pareja.
        El resto del horizonte nunca se convierte en órdenes pendientes.
        """
        tolerancia = Decimal('1e-8')  # error numérico de lotes, no económico
        def cantidad(valor):
            if not isfinite(float(valor)) or valor < 0:
                raise ValueError('Los lotes ejecutables deben ser finitos y no negativos.')
            return Decimal(str(round(valor, 10)))

        abiertas = {p.ticket: p for p in self._market.positions_open}
        previas = [p for p in resultado.posiciones if p.instante_apertura == -1]
        if len(set(tickets)) != len(tickets) or len(previas) != len(tickets):
            raise ValueError('Correspondencia de tickets y posiciones previas inválida.')
        acciones = []
        mapa = {}
        lados_raiz = set()
        for p, ticket in zip(previas, tickets):
            real = abiertas.get(ticket)
            if real is None:
                raise ValueError(f'Ticket previo inexistente: {ticket}')
            tipo = 'compra' if isinstance(real, Buy) else 'venta'
            if (p.tipo != tipo or p.precio_apertura != real.open
                    or abs(cantidad(p.lotes_apertura) - real.lots_open) > tolerancia):
                raise ValueError(f'La posición LP no corresponde al ticket {ticket}.')
            mapa[id(p)] = ticket

        for p in resultado.posiciones:
            if p.instante_apertura == 0:
                lots = cantidad(p.lotes_apertura)
                if p.tipo not in ('compra', 'venta') or p.escenario_apertura is not None:
                    raise ValueError('Apertura k=0 inválida.')
                if p.tipo in lados_raiz:
                    raise ValueError('Apertura k=0 duplicada para el mismo lado.')
                lados_raiz.add(p.tipo)
                apertura = precio.ask if p.tipo == 'compra' else precio.bid
                if p.precio_apertura != apertura or lots > Decimal(str(self._lots_max)) + tolerancia:
                    raise ValueError('Precio o volumen de apertura k=0 inválido.')
                if any(c.instante == 0 for c in p.cierres):
                    raise ValueError('Una apertura nueva no admite cierre simultáneo k=0.')
                if lots > Decimal('1e-9'):
                    acciones.append(('abrir', p.tipo, None, lots))
            elif p.instante_apertura == -1:
                ticket = mapa[id(p)]
                real = abiertas[ticket]
                cierres = [c for c in p.cierres if c.instante == 0]
                cantidades = [cantidad(c.lotes) for c in cierres]
                total = sum(cantidades, Decimal(0))
                if total > real.lots_open:
                    raise ValueError(f'Cierre excesivo para ticket {ticket}.')
                for cierre, lots in zip(cierres, cantidades):
                    if cierre.escenario is not None or cierre.precio_cierre != real.close_price(precio):
                        raise ValueError(f'Precio o rama de cierre inválidos para ticket {ticket}.')
                    if lots > 0:
                        acciones.append(('cerrar', p.tipo, ticket, lots))

        bn_antes = self._market.bn_acumulado
        for accion, tipo, ticket, lots in acciones:
            if accion == 'abrir':
                abrir = self._market.open_buy if tipo == 'compra' else self._market.open_sell
                posicion = abrir(precio, lots, timestamp)
                ticket, valor = posicion.ticket, posicion.open
            else:
                cierre = self._market.close_position(ticket, precio, timestamp, lots)
                valor = cierre.close
            if operaciones is not None:
                operaciones.append(OperacionEjecutada(accion, ticket, tipo, lots, valor, timestamp))
        return self._market.bn_acumulado - bn_antes
