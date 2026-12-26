"""Dobles explícitos de 012A; ningún DTO de aquí se atribuye al optimizador."""

from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from lp_model.resultado import (ProblemaSolver, ResultadoSolver, MagnitudesEscenario,
                                PosicionResultado, CierreResultado)
from mcpa.controlador_tracking import ControladorMPCTracking
from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
from predict_ia import PredictorFijo
from tracking.contracts import Action, TrackingDecision
from tracking.policy import TrackingPolicy


SPREAD, R, P0 = D('.00012'), D('.00100'), D('1.25000')
T0 = datetime(2026, 12, 24, 8)


def precio(bid=P0):
    from market import Price
    bid = D(bid)
    return Price(bid, bid + SPREAD)


class ScriptPolicy(TrackingPolicy):
    """Guion exclusivo de tests: no constituye ninguno de los modos 012B/C/D."""
    def __init__(self, decisiones, clasificar=True):
        self.decisiones = list(decisiones)
        self.contextos = []
        self.clasificar = clasificar

    @property
    def requiere_clasificacion(self):
        return self.clasificar

    def decidir(self, contexto):
        self.contextos.append(contexto)
        decision = self.decisiones.pop(0)
        return decision(contexto) if callable(decision) else decision


def inicio():
    return TrackingDecision(Action.START_PLAN, 'inicio de prueba', nuevo_ciclo=True)


def nodo(k):
    return TrackingDecision(Action.EXECUTE_NODE, 'nodo de prueba', nodo=k)


def replan(nuevo=False):
    return TrackingDecision(Action.REOPTIMIZE, 'replanificación de prueba', nuevo_ciclo=nuevo)


def controlador(decisiones, clasificar=True, n=5):
    return ControladorMPCTracking(
        PredictorFijo(['SUBE'] * n, R, SPREAD), None, TrayectoriaFalloPropuesta(),
        n, SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
        ScriptPolicy(decisiones, clasificar))


def ejecutar(c, i=10, bid=P0, historial=()):
    return c.ejecutar(i, precio(bid), T0 + timedelta(minutes=i), list(historial))


def cierre(k, precio_cierre, lots, rama='a'):
    return CierreResultado(k, None if k == 0 else rama, D(precio_cierre), lots)


def posicion(tipo='compra', k=0, lots=.01, bid=P0, cierres=(), rama='a'):
    p = precio(bid)
    return PosicionResultado(tipo, k, None if k in (-1, 0) else rama,
                             p.ask if tipo == 'compra' else p.bid, lots, tuple(cierres))


def resultado(posiciones=(), pl=0, bn=0, eq=0, magnitudes=None, n=5):
    mags = {(k, s): MagnitudesEscenario(0, 0, 0) for k in range(1, n + 1) for s in ('a', 'f')}
    mags.update(magnitudes or {})
    return ResultadoSolver(0, pl, bn, eq, mags, tuple(posiciones))


@contextmanager
def proveedor(respuestas, status=0):
    respuestas = iter(respuestas)
    llamadas = []

    class SolverDoble:
        def __init__(self, *args):
            self.ultimo_status = None
            self.ultimo_problema = None
            self.previas = []

        def set_precio_inicial(self, p):
            self.precio = p

        def set_precios(self, a, f):
            self.a, self.f = a, f

        def add_posiciones_pasadas(self, posiciones):
            self.previas.extend(posiciones)

        def solve(self, ta, tf, bn_acumulado, verbose):
            self.ultimo_problema = ProblemaSolver(
                self.precio, tuple(self.a), tuple(self.f),
                None if ta is None else tuple(ta), None if tf is None else tuple(tf),
                tuple(self.previas))
            self.ultimo_status = status
            llamadas.append((self.ultimo_problema, bn_acumulado))
            r = next(respuestas)
            if isinstance(r, Exception):
                raise r
            if callable(r):
                r = r(self.ultimo_problema, bn_acumulado)
            return None if r is None else (self.ultimo_problema, r)

    with patch('tracking.planificador.DifferencesSolver', SolverDoble):
        yield llamadas
