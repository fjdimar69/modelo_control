"""Preparación nominal mediante las APIs públicas validadas en SPEC-011A."""

from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from math import isfinite

from lp_model.differences_solver import DifferencesSolver
from mcpa.adaptador_lp import AdaptadorLP
from ortools.linear_solver import pywraplp
from tracking.captura import componente_config
from tracking.contracts import PriceSnapshot
from tracking.precios import validar_precio


class PlanificadorTracking:
    def __init__(self, predictor, calculador_trayectoria_acierto,
                 calculador_trayectoria_fallo, n_horizonte, spread, estrategia,
                 pip_size=Decimal('0.00001'), lots_max=0.1, solver_name='SCIP'):
        if isinstance(n_horizonte, bool) or not isinstance(n_horizonte, int) or n_horizonte < 1:
            raise ValueError('Horizonte entero positivo requerido.')
        if not isinstance(spread, Decimal) or not spread.is_finite() or spread <= 0:
            raise ValueError('Spread Decimal finito positivo requerido.')
        if pip_size != Decimal('0.00001') or lots_max != 0.1:
            raise ValueError('El backend nominal efectivo requiere q=.00001 y máximo=.10.')
        self.predictor = predictor
        self.generadores = (calculador_trayectoria_acierto, calculador_trayectoria_fallo)
        self.n_horizonte = n_horizonte
        self.spread, self.estrategia = spread, estrategia
        self.pip_size, self.lots_max, self.solver_name = pip_size, lots_max, solver_name
        self.ultimo_plan = None

    def configuracion(self):
        return (
            ('predictor', componente_config(self.predictor)),
            ('acierto', componente_config(self.generadores[0])),
            ('fallo', componente_config(self.generadores[1])),
            ('estrategia', componente_config(self.estrategia)),
            ('horizonte', self.n_horizonte), ('spread', self.spread),
            ('pip_size', self.pip_size), ('lots_max', self.lots_max),
            ('solver', self.solver_name), ('rejilla_lotes', Decimal('.01')),
        )

    def preparar(self, plan, precio, historial, market, al_fase):
        self.ultimo_plan = plan
        solver = None
        try:
            al_fase('prediccion')
            aciertos = self.predictor.predecir(deepcopy(historial), deepcopy(precio), self.n_horizonte)
            if len(aciertos) != self.n_horizonte:
                raise ValueError('Predicción de longitud incompatible con N.')
            previo = precio.bid
            fallos = []
            for pa in aciertos:
                validar_precio(pa)
                bid = 2 * previo - pa.bid
                pf = PriceSnapshot(bid, bid + self.spread).to_price()
                validar_precio(pf)
                fallos.append(pf)
                previo = pa.bid
            self.ultimo_plan = replace(plan, vista=replace(
                plan.vista, aciertos=tuple(PriceSnapshot.of(p) for p in aciertos),
                fallos=tuple(PriceSnapshot.of(p) for p in fallos)))

            al_fase('trayectorias')
            eq = market.magnitudes(precio).eq
            trayectorias = []
            for generador in self.generadores:
                trayectoria = None if generador is None else generador.calcular(
                    eq, plan.vista.origen_i, self.n_horizonte,
                    precios_acierto=deepcopy(aciertos), precios_fallo=deepcopy(fallos),
                    precio_actual=deepcopy(precio), open_trades=deepcopy(market.positions_open),
                )
                if trayectoria is not None and (len(trayectoria) != self.n_horizonte
                        or any(not isfinite(float(v)) for v in trayectoria)):
                    raise ValueError('Trayectoria no finita o de longitud incompatible.')
                trayectorias.append(trayectoria)
                campo = 'trayectoria_acierto' if len(trayectorias) == 1 else 'trayectoria_fallo'
                self.ultimo_plan = replace(self.ultimo_plan, **{
                    campo: None if trayectoria is None else tuple(trayectoria)})

            al_fase('adaptacion')
            anteriores = AdaptadorLP.traducir(market.positions_open)
            if tuple(t for t, _ in anteriores) != tuple(p.ticket for p in plan.posiciones_previas):
                raise ValueError('Inventario cambiado durante la preparación.')
            solver = DifferencesSolver(self.spread, self.estrategia, self.solver_name,
                                       self.lots_max, self.pip_size)
            solver.set_precio_inicial(deepcopy(precio))
            solver.set_precios(aciertos, fallos)
            solver.add_posiciones_pasadas([p for _, p in anteriores])
            al_fase('resolucion')
            respuesta = solver.solve(trayectorias[0], trayectorias[1],
                                     bn_acumulado=plan.bn_inicial, verbose=False)
            if respuesta is not None:
                problema, resultado = respuesta
                self.ultimo_plan = replace(self.ultimo_plan, problema=problema, resultado=resultado)
            if respuesta is None or solver.ultimo_status not in (
                    pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
                raise RuntimeError(f'Sin solución utilizable; status={solver.ultimo_status}.')
        finally:
            if solver is not None:
                self.ultimo_plan = replace(
                    self.ultimo_plan, status_solver=solver.ultimo_status,
                    problema=self.ultimo_plan.problema or solver.ultimo_problema)
        self.ultimo_plan = replace(self.ultimo_plan, vista=replace(self.ultimo_plan.vista, estado='activo'))
        return self.ultimo_plan
