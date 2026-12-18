"""MPC multitrayectoria con robustez distribucional L1.

Colocar en modelo_control/mcpa. No modifica TripsSolver ni Market.
Versión de reconstrucción del informe: radio Brier provisional y q ex post
por transferencia de masa. Pensado para backtest, no ejecución en vivo.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from decimal import Decimal
import math
from typing import Mapping

from ortools.linear_solver import pywraplp
from lp_model.trips_solver import TripsSolver, ResultadoTrips
from lp_model.solver_trips_estrategias import TripsSolverEstrategia
from market.market import Market
from market.buy import Buy
from market.sell import Sell
from market.position import _PIP_SIZE
from common.price import Price
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip


def validar_probabilidades(p: Mapping[str, float]) -> dict[str, float]:
    p = {str(k): float(v) for k, v in p.items()}
    if not p or any(not math.isfinite(v) or v < 0 for v in p.values()):
        raise ValueError('Probabilidades no válidas.')
    total = sum(p.values())
    if not math.isclose(total, 1, abs_tol=1e-9, rel_tol=0):
        raise ValueError(f'La suma de probabilidades es {total}, no 1.')
    return {k: v / total for k, v in p.items()}


def validar_radio(r: float) -> float:
    r = float(r)
    if not math.isfinite(r) or not 0 <= r <= 2:
        raise ValueError('Radio L1 fuera de [0, 2].')
    return r


class MaximizarEQdRobustoL1(TripsSolverEstrategia):
    """Dual exacto del mínimo sobre la bola L1 del simplex.

    probabilidades_por_hoja usa identificadores REALES de hojas del árbol.
    piso_eqd es un piso directo opcional, idéntico para todas las hojas.
    """
    def __init__(self, probabilidades_por_hoja, radio, piso_eqd=None):
        self.p = validar_probabilidades(probabilidades_por_hoja)
        self.radio = validar_radio(radio)
        self.piso_eqd = piso_eqd
        if piso_eqd is not None and not math.isfinite(float(piso_eqd)):
            raise ValueError('Piso EQd no finito.')

    def aplicar(self, contexto):
        lp = contexto.lp
        hojas = contexto.hojas
        if set(hojas) != set(self.p) or len(hojas) != len(self.p):
            raise ValueError('Las probabilidades no corresponden a las hojas.')
        e = {h: contexto.magnitudes[h, 'EQd'] for h in hojas}
        if self.piso_eqd is not None:
            for h in hojas:
                lp.Add(e[h] >= float(self.piso_eqd))
        if self.radio == 0:
            lp.Maximize(lp.Sum(self.p[h] * e[h] for h in hojas))
            return
        alpha = lp.NumVar(-lp.infinity(), lp.infinity(), 'DRO_alpha')
        rho = lp.NumVar(0, lp.infinity(), 'DRO_rho')
        s = {}
        for i, h in enumerate(hojas):
            s[h] = lp.NumVar(-lp.infinity(), lp.infinity(), f'DRO_s_{i}')
            lp.Add(s[h] <= rho)
            lp.Add(s[h] >= -rho)
            lp.Add(alpha + s[h] <= e[h])
        lp.Maximize(alpha + lp.Sum(self.p[h] * s[h] for h in hojas)
                    - self.radio * rho)


def distribucion_adversaria(p, eqd, radio):
    """Mínimo exacto para pagos fijos: mover masa de mayor a menor EQd.

    Es una verificación independiente del dual; no altera el MILP.
    Las soluciones q pueden no ser únicas. No agota radio si no mejora.
    """
    q = validar_probabilidades(p)
    if set(q) != set(eqd) or any(not math.isfinite(v) for v in eqd.values()):
        raise ValueError('Pagos incompatibles o no finitos.')
    restante = validar_radio(radio) / 2
    orden = sorted(q, key=lambda k: (eqd[k], k))
    i, j = 0, len(orden) - 1
    while restante > 1e-14 and i < j:
        bajo, alto = orden[i], orden[j]
        if eqd[bajo] >= eqd[alto]:
            break
        masa = min(restante, 1 - q[bajo], q[alto])
        q[bajo] += masa
        q[alto] -= masa
        restante -= masa
        if 1 - q[bajo] <= 1e-14:
            i += 1
        if q[alto] <= 1e-14:
            j -= 1
    return q, sum(q[k] * eqd[k] for k in q)


class PredictorProbabilidadesDeterminista:
    """Fixture sin entrenamiento ni datos futuros. IDs C0=UU, C1=UD, etc.

    Para dos movimientos rota (.4,.3,.2,.1) según instante % 4.
    Para otros horizontes marginaliza o reparte el prefijo de dos pasos.
    """
    def predecir_probabilidades(self, instante, historial, precio_actual, horizonte):
        base = (0.4, 0.3, 0.2, 0.1)
        desplazamiento = instante % 4
        base = base[desplazamiento:] + base[:desplazamiento]
        if horizonte == 1:
            pesos = (base[0] + base[1], base[2] + base[3])
        else:
            repeticiones = 2 ** (horizonte - 2)
            pesos = tuple(v / repeticiones for v in base for _ in range(repeticiones))
        return {f'C{i}': p for i, p in enumerate(pesos)}


@dataclass(frozen=True)
class CicloPrediccion:
    instante: int
    horizonte: int
    probabilidades: dict[str, float]


@dataclass(frozen=True)
class CicloMadurado:
    instante: int
    horizonte: int
    camino_real: str
    brier: float
    log_loss: float


class CalculadorRadioCausal:
    """Radio fijo o heurística Brier por horizonte; NO cobertura estadística."""
    def __init__(self, radio_fijo=0.20, radio_min=0.05, radio_max=0.60,
                 beta=0.25, ventana=30):
        self.radio_fijo = None if radio_fijo is None else validar_radio(radio_fijo)
        self.radio_min = validar_radio(radio_min)
        self.radio_max = validar_radio(radio_max)
        self.beta = float(beta)
        if (self.radio_min > self.radio_max or not math.isfinite(self.beta)
                or self.beta < 0 or not isinstance(ventana, int) or ventana < 1):
            raise ValueError('Configuración del radio no válida.')
        self.scores = defaultdict(lambda: deque(maxlen=ventana))

    def actualizar(self, ciclo: CicloMadurado):
        self.scores[ciclo.horizonte].append(ciclo.brier)

    def calcular(self, horizonte):
        if self.radio_fijo is not None:
            return self.radio_fijo
        scores = self.scores[horizonte]
        media = sum(scores) / len(scores) if scores else 0.0
        return min(self.radio_max, self.radio_min + self.beta * media)


@dataclass(frozen=True)
class EstadoControladorRobusto:
    instante: int
    timestamp: object
    precio_actual: Price
    horizonte: int
    probabilidades: dict[str, float]
    radio: float
    q_adversaria: dict[str, float]
    eqd_por_camino: dict[str, float]
    valor_nominal_politica: float
    valor_robusto_ex_post: float
    objetivo: float
    estado_solver: int
    pl_antes_operar: float
    eq_antes_operar: float
    bn_antes_operar: float
    pl_despues_operar: float
    eq_despues_operar: float
    bn_despues_operar: float
    operaciones_raiz: tuple
    posiciones_antes: tuple
    posiciones_despues: tuple
    ciclos_madurados: tuple


class ControladorRobusto:
    """n_horizonte cuenta movimientos futuros, no incluye la raíz.

    ejecutar devuelve (arbol, ResultadoTrips, EstadoControladorRobusto).
    Las ejecuciones deben ser consecutivas y representar un Range Bar exacto.
    El Market aportado es exclusivo de este controlador durante ejecutar.
    """
    def __init__(self, n_horizonte=2, incremento=Decimal('0.00100'), *,
                 predictor=None, calculador_radio=None, radio_fijo=0.20,
                 market=None, lots_max=0.10, lote_paso=0.01,
                 pip_size=Decimal('0.00001'), solver_name='SCIP', piso_eqd=None,
                 verbose=False):
        if not isinstance(n_horizonte, int) or isinstance(n_horizonte, bool) or n_horizonte < 1:
            raise ValueError('n_horizonte debe ser entero positivo.')
        self._n_horizonte = n_horizonte
        self._incremento = Decimal(str(incremento))
        if not self._incremento.is_finite() or self._incremento <= 0:
            raise ValueError('Incremento no válido.')
        self._pip_size = Decimal(str(pip_size))
        if self._pip_size != _PIP_SIZE:
            raise ValueError('pip_size debe coincidir con el de Market.')
        self._predictor = predictor if predictor is not None else PredictorProbabilidadesDeterminista()
        self._radio = calculador_radio if calculador_radio is not None else CalculadorRadioCausal(radio_fijo)
        self._market = market if market is not None else Market()
        self._lots_max, self._lote_paso = lots_max, lote_paso
        self._solver_name, self._piso_eqd, self._verbose = solver_name, piso_eqd, verbose
        self._estados = []
        self._pendientes = []
        self._observaciones = {}
        self._ultimo_instante = None
        self._bloqueado = False

    @property
    def market(self):
        return self._market

    @property
    def estados(self):
        return list(self._estados)

    @property
    def ultimo_estado(self):
        return self._estados[-1] if self._estados else None

    def set_candles(self, candles):
        # Compatibilidad de llamada únicamente; no leer precios futuros.
        pass

    def _madurar(self, instante):
        madurados = []
        pendientes = []
        for c in self._pendientes:
            if c.instante + c.horizonte > instante:
                pendientes.append(c)
                continue
            indice = 0
            for k in range(c.instante + 1, c.instante + c.horizonte + 1):
                delta = self._observaciones[k] - self._observaciones[k - 1]
                indice = 2 * indice + int(delta < 0)
            camino = f'C{indice}'
            brier = sum((p - float(j == camino)) ** 2 for j, p in c.probabilidades.items())
            p_real = c.probabilidades[camino]
            log_loss = -math.log(p_real) if p_real > 0 else math.inf
            madurado = CicloMadurado(c.instante, c.horizonte, camino, brier, log_loss)
            self._radio.actualizar(madurado)
            madurados.append(madurado)
        self._pendientes = pendientes
        return tuple(madurados)

    @staticmethod
    def _identificar_hojas(arbol):
        """Mapea Cj a hoja por historia, no por orden de enumeración."""
        salida = {}
        for hoja in arbol.hojas():
            actual = hoja
            bits = []
            while (padre := arbol.padre(actual.id)) is not None:
                delta = actual.precio.bid - padre.precio.bid
                if delta == 0:
                    raise ValueError('Rama sin movimiento.')
                bits.append('0' if delta > 0 else '1')
                actual = padre
            camino = f'C{int("".join(reversed(bits)), 2)}'
            if camino in salida:
                raise ValueError('Camino duplicado.')
            salida[camino] = hoja.id
        return salida

    def _snapshot(self):
        return tuple((p.ticket, type(p).__name__, p.open, p.lots_open)
                     for p in self._market.positions_open)

    def _aplicar_raiz(self, operaciones, precio, timestamp):
        # Validar todo antes de mutar Market. Cerrar primero; el orden no
        # cambia magnitudes con el modelo actual. Market no es transaccional.
        posiciones = {p.ticket: p for p in self._market.positions_open}
        disponibles = {t: p.lots_open for t, p in posiciones.items()}
        cierres, aperturas = [], []
        paso = Decimal(str(self._lote_paso))
        for op in operaciones:
            lotes = Decimal(str(op.lotes))
            if not lotes.is_finite() or lotes <= 0 or lotes % paso != 0:
                raise ValueError(f'Lotes no válidos: {op}')
            if op.tipo in ('CERRAR_BUY', 'CERRAR_SELL'):
                prefijo, sep, ticket = op.posicion.partition(':')
                if prefijo != 'pasada' or not sep:
                    raise ValueError(f'Cierre raíz no referido a ticket previo: {op}')
                ticket = int(ticket)
                clase = Buy if op.tipo == 'CERRAR_BUY' else Sell
                if ticket not in posiciones or not isinstance(posiciones[ticket], clase):
                    raise ValueError(f'Ticket o lado no válido: {ticket}')
                disponibles[ticket] -= lotes
                if disponibles[ticket] < 0 or op.precio != posiciones[ticket].close_price(precio):
                    raise ValueError(f'Cierre no válido: {op}')
                cierres.append((ticket, lotes))
            elif op.tipo in ('ABRIR_BUY', 'ABRIR_SELL'):
                esperado = precio.ask if op.tipo == 'ABRIR_BUY' else precio.bid
                if op.precio != esperado:
                    raise ValueError(f'Precio de apertura no válido: {op}')
                aperturas.append((op.tipo, lotes))
            else:
                raise ValueError(f'Operación no reconocida: {op}')
        for ticket, lotes in cierres:
            self._market.close_position(ticket, precio, timestamp, lotes)
        for tipo, lotes in aperturas:
            abrir = self._market.open_buy if tipo == 'ABRIR_BUY' else self._market.open_sell
            abrir(precio, lotes, timestamp)

    def ejecutar(self, instante, precio_actual, timestamp, historial, *, n_horizonte=None):
        if self._bloqueado:
            raise RuntimeError('Controlador bloqueado tras un fallo; revisar estado y Market.')
        h = self._n_horizonte if n_horizonte is None else n_horizonte
        if not isinstance(h, int) or isinstance(h, bool) or h < 1:
            raise ValueError('Horizonte inválido.')
        bid, ask = precio_actual.bid, precio_actual.ask
        if not bid.is_finite() or not ask.is_finite() or ask < bid:
            raise ValueError('Precio no válido.')
        if not isinstance(instante, int) or isinstance(instante, bool):
            raise ValueError('Instante debe ser entero.')
        if self._ultimo_instante is not None:
            if instante != self._ultimo_instante + 1:
                raise ValueError('Se requieren instantes consecutivos.')
            delta = bid - self._observaciones[self._ultimo_instante]
            if abs(delta) != self._incremento:
                raise ValueError('Movimiento distinto de un Range Bar exacto.')

        # Si ocurre una excepción después de actualizar el estado causal,
        # impedir reintentos silenciosos o doble ejecución de operaciones.
        self._bloqueado = True
        self._observaciones[instante] = bid
        madurados = self._madurar(instante)
        radio = self._radio.calcular(h)
        antes = self._market.magnitudes(precio_actual)
        posiciones_antes = self._snapshot()

        datos = DatosMultitrip(precio_inicial=precio_actual, horizonte=h,
                               incremento=self._incremento)
        arbol = GeneradorMultitrip().generar(datos)
        arbol.validar()
        hojas = self._identificar_hojas(arbol)
        p = validar_probabilidades(self._predictor.predecir_probabilidades(
            instante, historial, precio_actual, h))
        if set(p) != set(hojas) or len(p) != 2 ** h:
            raise ValueError('El predictor no cubre todos los caminos.')
        estrategia = MaximizarEQdRobustoL1({hojas[j]: p[j] for j in p}, radio,
                                          self._piso_eqd)
        solver = TripsSolver(arbol=arbol, market=self._market, estrategia=estrategia,
                             lots_max=self._lots_max, lote_paso=self._lote_paso,
                             pip_size=self._pip_size, solver_name=self._solver_name)
        resultado: ResultadoTrips = solver.solve(verbose=self._verbose)
        if resultado.estado != pywraplp.Solver.OPTIMAL:
            raise RuntimeError('No se ejecutan operaciones sin óptimo certificado.')
        eqd = {j: resultado.nodos[hojas[j]].magnitudes['EQd'] for j in p}
        q, robusto = distribucion_adversaria(p, eqd, radio)
        nominal = sum(p[j] * eqd[j] for j in p)
        if not math.isclose(robusto, resultado.objetivo, abs_tol=1e-5, rel_tol=1e-7):
            raise RuntimeError(f'Dual y peor caso discrepan: {resultado.objetivo}, {robusto}')

        raiz = resultado.nodos[arbol.raiz.id]
        if not math.isclose(antes.eq, raiz.magnitudes['EQa'], abs_tol=1e-5):
            raise RuntimeError('EQa del solver no coincide con Market.')
        self._aplicar_raiz(raiz.operaciones, precio_actual, timestamp)
        despues = self._market.magnitudes(precio_actual)
        for real, clave in ((despues.eq, 'EQd'), (despues.pl, 'PLd'),
                           (despues.bn_acumulado, 'BN')):
            if not math.isclose(real, raiz.magnitudes[clave], abs_tol=1e-5, rel_tol=1e-7):
                raise RuntimeError(f'{clave} no coincide después de operar; revisar Market.')
        estado = EstadoControladorRobusto(
            instante, timestamp, precio_actual, h, dict(p), radio, q, eqd,
            nominal, robusto, resultado.objetivo, resultado.estado,
            antes.pl, antes.eq, antes.bn_acumulado, despues.pl, despues.eq,
            despues.bn_acumulado, tuple(raiz.operaciones), posiciones_antes,
            self._snapshot(), madurados)
        self._pendientes.append(CicloPrediccion(instante, h, dict(p)))
        self._ultimo_instante = instante
        self._estados.append(estado)
        self._bloqueado = False
        return arbol, resultado, estado
