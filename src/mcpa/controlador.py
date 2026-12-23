import datetime
from decimal import Decimal

from typing import List, Optional, Tuple

from drawing.forex_drawing import ForexDrawing
from drawing.predictor_drawing import PredictorDrawing
from lp_model.differences_solver import DifferencesSolver
from lp_model.resultado import ProblemaSolver, ResultadoSolver
from lp_model.differences_solver_estrategias import SolverEstrategia
from common import Candle
from market.market import Market
from mcpa.adaptador_lp import AdaptadorLP
from mcpa.estado import EstadoControlador, Price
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
        calculador_trayectoria_acierto: CalculadorTrayectoriaBase,
        calculador_trayectoria_fallo: CalculadorTrayectoriaBase,
        n_horizonte: int,
        spread: Decimal,
        estrategia: SolverEstrategia,
        pip_size: Decimal = Decimal('0.00001'),
        lots_max: float = 0.1,
        solver_name: str = 'SCIP',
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
        """
        Ejecuta un ciclo completo del controlador MPC.

        1. Lee magnitudes del Market al precio de apertura de la vela.
        2. Construye el EstadoControlador.
        3. Predice los precios de acierto k=1..N.
        4. Calcula los precios de fallo por simetría.
        5. Calcula la trayectoria de referencia.
        6. Enriquece el estado con precios y trayectoria.
        7. Traduce posiciones abiertas a estructuras LP.
        8. Resuelve el modelo LP.
        9. Aplica las decisiones k=0 sobre el Market.

        Parameters
        ----------
        instante  : Índice temporal actual en la serie de velas.
        vela      : Vela actual. Su precio de apertura es k=0.
        historial : Últimas N velas anteriores (entrada del predictor).

        Returns
        -------
        (ProblemaSolver, ResultadoSolver, EstadoControlador) si factible,
        None si infactible.
        """
        #precio_actual = vela.open
        #timestamp = vela.timestamp

        # 1. Magnitudes del mercado en k=0
        mag = self._market.magnitudes(precio_actual)

        # 2. Construcción del estado
        estado = EstadoControlador(
            instante=instante,
            precio_actual=precio_actual,
            historial=historial,
            posiciones_abiertas=self._market.positions_open,
        )
        estado.pl_antes_operar = mag.pl
        estado.eq_antes_operar = mag.eq

        # 3-4. Predicción de los precios acierto
        precios_acierto = self._predictor.predecir(
            historial,
            precio_actual,
            self._n_horizonte,
        )

        # 4. Calcula los precios fallo a partir de los precios acierto y el precio actual, por simetría
        precios_fallo = self._calcular_fallo(precio_actual, precios_acierto)

        # 5. Calcula trayectorias (acierto y/o fallo según la estrategia activa)
        trayectoria_acierto = self._trayectoria_acierto.calcular(
            mag.eq,
            instante,
            self._n_horizonte,
            precios_acierto=precios_acierto,
            precios_fallo=precios_fallo,
            precio_actual=precio_actual,
            open_trades=self._market.positions_open,
        )
        trayectoria_fallo = self._trayectoria_fallo.calcular(  
            mag.eq,
            instante,
            self._n_horizonte,
            precios_acierto=precios_acierto,
            precios_fallo=precios_fallo,
            precio_actual=precio_actual,
            open_trades=self._market.positions_open,
        )

        # 6. Enriquecer estado
        estado.precios_acierto = precios_acierto
        estado.precios_fallo = precios_fallo
        estado.trayectoria_acierto = trayectoria_acierto
        estado.trayectoria_fallo = trayectoria_fallo

        # 7. Traducir posiciones a LP
        pas = AdaptadorLP.traducir(self._market.positions_open)
        tickets = [t for t, _ in pas]
        posiciones_lp = [p for _, p in pas]


        # Gráfica 1: historial + predicción + reales. Problema que se va a resolver
        # Esta linea es TRUCO, porque conoce los precsios futuros reales, que en la vida real no se conocen. Solo para depuración y análisis.
        precios_reales_futuros = self._candles[instante + 1: instante + 1 + self._n_horizonte]
        PredictorDrawing().draw(
            historial=historial,
            precio_actual=precio_actual,
            precios_acierto=estado.precios_acierto,
            precios_reales=precios_reales_futuros,
            instante=instante,
        )

        # 8. Resolver modelo LP
        solver = DifferencesSolver(
            spread=self._spread,
            estrategia=self._estrategia,
            solver_name=self._solver_name,
            lots_max=self._lots_max,
            pip_size=self._pip_size,
        )
        solver.set_precio_inicial(precio_actual)
        solver.set_precios(precios_acierto, precios_fallo)
        solver.add_posiciones_pasadas(posiciones_lp)

        resultado = solver.solve(
            trayectoria_acierto=trayectoria_acierto,
            trayectoria_fallo=trayectoria_fallo,
            bn_acumulado=mag.bn_acumulado,
            verbose=True,
        )
        if resultado is None:
            return None

        problema, res = resultado


        # Gráfica 2: Solucion del solver justo ahora, antes de aplicar decisiones k=0
        ForexDrawing().draw(
            problema=problema,
            solucion=res,
            titulo=f'Instante k={instante} — Solver y posiciones',
        )

        # 9. Aplicar decisiones k=0, midiendo el beneficio neto generado por los cierres ejecutados en este ciclo
        bn_k0 = self._aplicar_decisiones_k0(res, tickets, precio_actual, timestamp)

        # 9.1. Magnitudes del mercado en k=0, después de operar
        magnitudes_despues = self._market.magnitudes(precio_actual)
        estado.pl_despues_operar = magnitudes_despues.pl
        estado.eq_despues_operar = magnitudes_despues.eq
        estado.bn_al_cerrar = bn_k0

        # 10. Enriquece el estado
        estado.eq_acierto_k1 = res.eq(1, 'a');
        estado.eq_fallo_k1 = res.eq(1, 'f');

        # 11. Guardar el estado en la lista, y guarda el último estado
        self._estados.append(estado)
        self._ultimo_estado = estado

        # 12. Devolver todo para análisis y depuración
        return problema, res, estado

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
        self,
        resultado: ResultadoSolver,
        tickets: List[int],
        precio: Price,
        timestamp,
    ) -> Decimal:
        """
        Aplica las decisiones k=0 del solver sobre el Market.

        Returns
        -------
        Beneficio neto generado por los cierres ejecutados en este ciclo.
        """
        bn_antes = self._market.bn_acumulado
        idx_past = 0
        for pos_res in resultado.posiciones:
            if pos_res.instante_apertura == 0 and pos_res.lotes_apertura > 1e-9:
                lots = Decimal(str(round(pos_res.lotes_apertura, 10)))
                if pos_res.tipo == 'compra':
                    self._market.open_buy(precio, lots, timestamp)
                else:
                    self._market.open_sell(precio, lots, timestamp)
            elif pos_res.instante_apertura == -1:
                if idx_past < len(tickets):
                    ticket = tickets[idx_past]
                    idx_past += 1
                    for cierre in pos_res.cierres:
                        if cierre.instante == 0:
                            self._market.close_position(
                                ticket,
                                precio,
                                timestamp,
                                Decimal(str(round(cierre.lotes, 10))),
                            )
        return self._market.bn_acumulado - bn_antes
