"""Orquestación nominal independiente: no hereda ni usa ControladorMPC."""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

from common.price import Price
from market.market import Market
from tracking.captura import ExecutionEvidence, componente_config, snapshot
from tracking.contracts import (
    Action, CandleSnapshot, CycleState, Event, Observation, OptimizationPlanState,
    PlanView, PriceSnapshot, ThresholdCheck, TrackingContext, TrackingDecision,
    TrackingExecutionError, TrackingRecord,
)
from tracking.ejecutor import EjecutorPlan
from tracking.planificador import PlanificadorTracking
from tracking.policy import TrackingPolicy
from tracking.precios import observar, validar_precio, validar_reloj


class ControladorMPCTracking:
    def __init__(self, predictor, calculador_trayectoria_acierto,
                 calculador_trayectoria_fallo, n_horizonte, spread, estrategia,
                 policy: TrackingPolicy, pip_size=Decimal('0.00001'),
                 lots_max=0.1, solver_name='SCIP'):
        if not isinstance(policy, TrackingPolicy) or type(policy.requiere_clasificacion) is not bool:
            raise TypeError('Se requiere una TrackingPolicy con capacidad explícita.')
        self._policy = policy
        self._planificador = PlanificadorTracking(
            predictor, calculador_trayectoria_acierto, calculador_trayectoria_fallo,
            n_horizonte, spread, estrategia, pip_size, lots_max, solver_name)
        self._ejecutor = EjecutorPlan()
        self._market = Market()
        self._ejecucion_id = uuid4().hex
        self._registros = []
        self._planes, self._ciclos = {}, {}
        self._plan, self._ciclo = None, None
        self._fallado = False
        self._configuracion = self._planificador.configuracion() + (
            ('policy', componente_config(policy)), ('tolerancia_precio', Decimal(0)),)

    @property
    def n_horizonte(self):
        return self._planificador.n_horizonte

    @property
    def market(self):
        """API pública para consultar/preparar estado inicial, como en la referencia."""
        return self._market

    @property
    def ejecucion_id(self):
        return self._ejecucion_id

    @property
    def registros(self):
        return tuple(self._registros)

    @property
    def planes(self):
        return tuple(self._planes.values())

    @property
    def ciclos(self):
        return tuple(self._ciclos.values())

    @property
    def detenido(self):
        return self._fallado

    def _guardar_plan(self, plan):
        self._plan = plan
        self._planes[plan.vista.id] = plan

    def _cerrar_plan(self, estado):
        if self._plan is not None:
            self._ejecutor.invalidar(self._plan.vista.id)
            self._guardar_plan(replace(self._plan, vista=replace(self._plan.vista, estado=estado)))

    def _cerrar_ciclo(self, motivo, estado='terminado'):
        if self._ciclo is not None:
            self._ciclo = replace(self._ciclo, estado=estado, motivo_fin=motivo)
            self._ciclos[self._ciclo.id] = self._ciclo

    def _nuevo_ciclo(self, i, logico, precio):
        self._ciclo = CycleState(
            f'{self.ejecucion_id}:C{len(self._ciclos)}', i, logico, self.market.eq_real(precio))
        self._ciclos[self._ciclo.id] = self._ciclo

    def _nuevo_plan(self, i, logico, precio, timestamp, historial, fase, evidencia):
        antes = snapshot(self.market, precio)
        plan = OptimizationPlanState(
            PlanView(f'{self.ejecucion_id}:P{len(self._planes)}', self._ciclo.id,
                     i, logico, timestamp, self.n_horizonte),
            antes.magnitudes.bn_acumulado,
            tuple(sorted(antes.abiertas, key=lambda p: p.ticket)), PriceSnapshot.of(precio))
        self._guardar_plan(plan)  # ID reservado también para intentos fallidos.

        def progreso(nombre):
            self._guardar_plan(self._planificador.ultimo_plan)
            fase(nombre)

        try:
            plan = self._planificador.preparar(plan, precio, historial, self.market, progreso)
        finally:
            self._guardar_plan(self._planificador.ultimo_plan)
        self._guardar_plan(self._ejecutor.vincular(plan))
        fase('plan_resuelto', 0)
        self._aplicar_nodo(0, precio, timestamp, evidencia, fase)

    def _aplicar_nodo(self, k, precio, timestamp, evidencia, fase):
        fase('aplicacion', k)
        try:
            plan = self._ejecutor.ejecutar_nodo(self._plan, k, precio, timestamp,
                                              self.market, evidencia)
        finally:
            if self._ejecutor.ultimo_plan is not None:
                self._guardar_plan(self._ejecutor.ultimo_plan)
        self._guardar_plan(plan)
        fase('nodo_ejecutado', k)

    def ejecutar(self, instante, precio_actual, timestamp, historial) -> TrackingRecord:
        if self.detenido:
            raise RuntimeError('Escenario detenido; se requiere una instancia independiente.')
        logico = len(self._registros)
        evidencia = ExecutionEvidence()
        ciclo_antes, plan_antes = self._ciclo, self._plan
        antes = snapshot(self.market, precio_actual, valorar=False)
        despues = antes
        observacion = Observation(Event.START)
        if plan_antes is not None:
            vista = plan_antes.vista
            esperado = instante - vista.origen_i if type(instante) is int else vista.k + 1
            indice = esperado - 1
            observacion = Observation(
                Event.UNCLASSIFIED, esperado,
                vista.aciertos[indice] if 0 <= indice < len(vista.aciertos) else None,
                vista.fallos[indice] if 0 <= indice < len(vista.fallos) else None)
        decision, umbral, error = None, None, None
        historia = ()
        precio = None

        def fase(nombre, k=None):
            evidencia.fase(nombre, self._ciclo, self._plan,
                           snapshot(self.market, precio_actual), k)

        try:
            if isinstance(precio_actual, Price):
                precio = PriceSnapshot.of(precio_actual)
            historia = tuple(CandleSnapshot.of(v) for v in historial)
            validar_precio(precio_actual)
            validar_reloj(instante, timestamp, historial,
                          self._registros[-1] if self._registros else None)
            if historial and PriceSnapshot.of(historial[-1].close) != precio:
                raise ValueError('Precio actual incompatible con el cierre del histórico.')
            antes = snapshot(self.market, precio_actual)
            fase('valoracion')
            vista = None if self._plan is None else self._plan.vista
            # Capturar ambas ramas incluso si la clasificación exacta falla.
            observacion = observar(vista, instante, precio_actual, False)
            if self._policy.requiere_clasificacion:
                observacion = observar(vista, instante, precio_actual, True)
            contexto = TrackingContext(instante, logico, timestamp, precio, antes,
                                       self._ciclo, vista, observacion)
            fase('consulta_policy', observacion.k)
            decision = self._policy.decidir(contexto)
            if not isinstance(decision, TrackingDecision):
                raise TypeError('La policy debe devolver TrackingDecision.')
            self._ejecutor.validar_decision(decision, contexto, self._policy.requiere_clasificacion)
            if decision.umbral is not None:
                referencia = self._ciclo.eq_referencia
                umbral = ThresholdCheck(referencia, decision.umbral, referencia + decision.umbral,
                                        self.market.eq_real(precio_actual) - referencia)
                fase('comprobacion_umbral', observacion.k)
            accion = decision.accion
            if accion == Action.ERROR:
                raise RuntimeError(decision.motivo)
            if accion == Action.EXECUTE_NODE:
                self._aplicar_nodo(decision.nodo, precio_actual, timestamp, evidencia, fase)
            else:
                self._cerrar_plan('abandonado')
                if accion == Action.CLOSE_AND_RESTART:
                    fase('liquidacion', observacion.k)
                    self._ejecutor.liquidar(precio_actual, timestamp, self.market, evidencia)
                    fase('liquidado', observacion.k)
                # El anterior queda archivado; no asociarlo al ciclo que comienza.
                self._plan = None
                if decision.nuevo_ciclo:
                    self._cerrar_ciclo(decision.motivo)
                    self._nuevo_ciclo(instante, logico, precio_actual)
                    fase('referencia_ciclo', 0)
                self._nuevo_plan(instante, logico, precio_actual, timestamp,
                                 historial, fase, evidencia)
            despues = snapshot(self.market, precio_actual)
            fase('ejecutado', self._plan.vista.k)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
            self._fallado = True
            self._cerrar_plan('error')
            self._cerrar_ciclo(error, 'error')
            observacion = replace(observacion, evento=Event.ERROR)
            try:
                validar_precio(precio_actual)
                despues = snapshot(self.market, precio_actual)
            except Exception as valoracion_error:
                despues = snapshot(self.market, precio_actual, valorar=False)
                error += f'; valoración posterior no disponible: {valoracion_error}'
            evidencia.fase('error', self._ciclo, self._plan, despues, observacion.k)
        record = TrackingRecord(
            self.ejecucion_id, instante, logico, timestamp, precio, historia, antes, despues,
            observacion, decision, ciclo_antes, self._ciclo, plan_antes, self._plan,
            tuple(evidencia.fases), tuple(evidencia.propuestas), tuple(evidencia.operaciones),
            umbral, self._configuracion, error)
        self._registros.append(record)
        if error is not None:
            raise TrackingExecutionError(record)
        return record
