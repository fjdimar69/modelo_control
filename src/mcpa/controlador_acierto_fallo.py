from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from lp_model.differences_solver import DifferencesSolver
from lp_model.resultado import ProblemaSolver, ResultadoSolver
from lp_model.differences_solver_estrategias import SolverEstrategia
from common import Candle
from mcpa.adaptador_lp import AdaptadorLP
from mcpa.controlador import ControladorMPC
from mcpa.estado import EstadoControlador, Price
from mcpa.trayectoria_base import CalculadorTrayectoriaBase
from predict_ia.predictor_base import PredictorBase


class ControladorAciertoFallo(ControladorMPC):
    """
    Controlador con lógica de circuito acierto/fallo.

    - Si falla en un nodo k: rompe el plan y reoptimiza (aplicando k=0).
    - Si acierta: aplica operaciones del nodo k en escenario 'a'.
    - Si acierta en el último nodo (k=N): aplica k=N y arranca un nuevo plan,
      reoptimizando y aplicando k=0 en el mismo instante.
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
        super().__init__(
            predictor=predictor,
            calculador_trayectoria_acierto=calculador_trayectoria_acierto,
            calculador_trayectoria_fallo=calculador_trayectoria_fallo,
            n_horizonte=n_horizonte,
            spread=spread,
            estrategia=estrategia,
            pip_size=pip_size,
            lots_max=lots_max,
            solver_name=solver_name,
        )
        self._plan_activo: Optional[dict] = None

    def ejecutar(
        self,
        instante: int,
        precio_actual: Price,
        timestamp: datetime,
        historial: List[Candle],
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver, EstadoControlador]]:
        if self._plan_activo is None:
            return self._optimizar_y_aplicar_k0(
                instante=instante,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

        plan = self._plan_activo
        k = plan['k_siguiente']

        if k > self._n_horizonte:
            self._plan_activo = None
            return self._optimizar_y_aplicar_k0(
                instante=instante,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

        precio_a_k = plan['precios_acierto'][k - 1]
        precio_f_k = plan['precios_fallo'][k - 1]
        acierta = self._es_acierto(precio_actual, precio_a_k, precio_f_k)

        if not acierta:
            self._plan_activo = None
            return self._optimizar_y_aplicar_k0(
                instante=instante,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

        # Acierta: aplicar nodo k del escenario 'a'
        estado = self._crear_estado_base(
            instante=instante,
            precio_actual=precio_actual,
            historial=historial,
            precios_acierto=plan['precios_acierto'],
            precios_fallo=plan['precios_fallo'],
            trayectoria_acierto=plan['trayectoria_acierto'],
            trayectoria_fallo=plan['trayectoria_fallo'],
        )

        bn_k = self._aplicar_nodo_plan(
            plan=plan,
            k=k,
            escenario='a',
            precio=precio_actual,
            timestamp=timestamp,
        )

        magnitudes_despues = self._market.magnitudes(precio_actual)
        estado.pl_despues_operar = magnitudes_despues.pl
        estado.eq_despues_operar = magnitudes_despues.eq
        estado.bn_al_cerrar = bn_k

        res: ResultadoSolver = plan['resultado']
        estado.eq_acierto_k1 = res.eq(k, 'a')
        estado.eq_fallo_k1 = res.eq(k, 'f')

        self._estados.append(estado)
        self._ultimo_estado = estado

        # Caso especial pedido: acierta en último instante -> nuevo plan + k=0
        if k == self._n_horizonte:
            self._plan_activo = None
            return self._optimizar_y_aplicar_k0(
                instante=instante,
                precio_actual=precio_actual,
                timestamp=timestamp,
                historial=historial,
            )

        plan['k_siguiente'] = k + 1
        return plan['problema'], plan['resultado'], estado

    # ------------------------------------------------------------------
    # Helpers internos
    # ------------------------------------------------------------------

    @staticmethod
    def _es_acierto(precio_real: Price, precio_acierto: Price, precio_fallo: Price) -> bool:
        d_a = abs(precio_real.bid - precio_acierto.bid)
        d_f = abs(precio_real.bid - precio_fallo.bid)
        return d_a <= d_f

    def _crear_estado_base(
        self,
        instante: int,
        precio_actual: Price,
        historial: List[Candle],
        precios_acierto: List[Price],
        precios_fallo: List[Price],
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
    ) -> EstadoControlador:
        mag = self._market.magnitudes(precio_actual)
        estado = EstadoControlador(
            instante=instante,
            precio_actual=precio_actual,
            historial=historial,
            posiciones_abiertas=self._market.positions_open,
        )
        estado.pl_antes_operar = mag.pl
        estado.eq_antes_operar = mag.eq
        estado.precios_acierto = precios_acierto
        estado.precios_fallo = precios_fallo
        estado.trayectoria_acierto = trayectoria_acierto
        estado.trayectoria_fallo = trayectoria_fallo
        return estado

    def _optimizar_y_aplicar_k0(
        self,
        instante: int,
        precio_actual: Price,
        timestamp: datetime,
        historial: List[Candle],
    ) -> Optional[Tuple[ProblemaSolver, ResultadoSolver, EstadoControlador]]:
        estado = self._crear_estado_base(
            instante=instante,
            precio_actual=precio_actual,
            historial=historial,
            precios_acierto=[],
            precios_fallo=[],
            trayectoria_acierto=[],
            trayectoria_fallo=[],
        )

        precios_acierto = self._predictor.predecir(
            historial,
            precio_actual,
            self._n_horizonte,
        )
        precios_fallo = self._calcular_fallo(precio_actual, precios_acierto)

        mag = self._market.magnitudes(precio_actual)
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

        estado.precios_acierto = precios_acierto
        estado.precios_fallo = precios_fallo
        estado.trayectoria_acierto = trayectoria_acierto
        estado.trayectoria_fallo = trayectoria_fallo

        pas = AdaptadorLP.traducir(self._market.positions_open)
        tickets_pasados_lista = [t for t, _ in pas]
        posiciones_lp = [p for _, p in pas]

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

        # Mapear posiciones pasadas del resultado a tickets reales (orden solver)
        tickets_pasados_idx: Dict[int, int] = {}
        idx_past = 0
        for idx, pos_res in enumerate(res.posiciones):
            if pos_res.instante_apertura == -1 and idx_past < len(tickets_pasados_lista):
                tickets_pasados_idx[idx] = tickets_pasados_lista[idx_past]
                idx_past += 1

        plan = {
            'problema': problema,
            'resultado': res,
            'precios_acierto': precios_acierto,
            'precios_fallo': precios_fallo,
            'trayectoria_acierto': trayectoria_acierto,
            'trayectoria_fallo': trayectoria_fallo,
            'tickets_pasados_idx': tickets_pasados_idx,
            'tickets_nuevos_idx': {},
            'k_siguiente': 1,
        }

        # Siempre que se optimiza: aplicar k=0
        bn_k0 = self._aplicar_nodo_plan(
            plan=plan,
            k=0,
            escenario=None,
            precio=precio_actual,
            timestamp=timestamp,
        )

        magnitudes_despues = self._market.magnitudes(precio_actual)
        estado.pl_despues_operar = magnitudes_despues.pl
        estado.eq_despues_operar = magnitudes_despues.eq
        estado.bn_al_cerrar = bn_k0
        estado.eq_acierto_k1 = res.eq(1, 'a')
        estado.eq_fallo_k1 = res.eq(1, 'f')

        self._plan_activo = plan
        self._estados.append(estado)
        self._ultimo_estado = estado

        return problema, res, estado

    def _aplicar_nodo_plan(
        self,
        plan: dict,
        k: int,
        escenario: Optional[str],
        precio: Price,
        timestamp: datetime,
    ) -> Decimal:
        res: ResultadoSolver = plan['resultado']
        tickets_pasados_idx: Dict[int, int] = plan['tickets_pasados_idx']
        tickets_nuevos_idx: Dict[int, int] = plan['tickets_nuevos_idx']

        bn_antes = self._market.bn_acumulado

        # 1) Aperturas en el nodo (k, escenario)
        for idx, pos_res in enumerate(res.posiciones):
            if pos_res.instante_apertura != k:
                continue
            if pos_res.lotes_apertura <= 1e-9:
                continue
            if pos_res.escenario_apertura != escenario:
                continue
            if idx in tickets_nuevos_idx:
                continue

            lots = Decimal(str(round(pos_res.lotes_apertura, 10)))
            if pos_res.tipo == 'compra':
                pos = self._market.open_buy(precio, lots, timestamp)
            else:
                pos = self._market.open_sell(precio, lots, timestamp)
            tickets_nuevos_idx[idx] = pos.ticket

        # 2) Cierres en el nodo (k, escenario)
        for idx, pos_res in enumerate(res.posiciones):
            for cierre in pos_res.cierres:
                if cierre.instante != k:
                    continue
                if cierre.escenario != escenario:
                    continue

                if pos_res.instante_apertura == -1:
                    ticket = tickets_pasados_idx.get(idx)
                else:
                    ticket = tickets_nuevos_idx.get(idx)

                if ticket is None:
                    continue

                self._market.close_position(
                    ticket=ticket,
                    price=precio,
                    time=timestamp,
                    lots=Decimal(str(round(cierre.lotes, 10))),
                )

        return self._market.bn_acumulado - bn_antes
