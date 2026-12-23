"""SPEC-006D v0.2: selección de suelos, exclusivamente Differences/SUMA_PONDERADA.

Desde la raíz, PowerShell::

    $env:PYTHONPATH='src'
    ./env311/Scripts/python.exe -B experiments/001-differences_solver/experimentos_seleccion_trayectoria_fallo.py
    .../python.exe -B experiments/001-differences_solver/experimentos_seleccion_trayectoria_fallo.py --autotest
    .../python.exe -B experiments/001-differences_solver/experimentos_seleccion_trayectoria_fallo.py --trayectorias T01 T03 --escenarios 01 06

Sin argumentos: matriz, búsqueda, vecindad, repeticiones y validación reservada.
Una selección CLI parcial solo ejecuta su matriz y no declara elección global.
No se ejecutan otros solvers, modos, predictores, controladores ni backtests.
Los imports de auditores existentes contienen referencias a FullModelContext;
importarlos no construye ni resuelve FullDifferencesSolver ni lanza sus tests.
Se mantienen las ecuaciones y parámetros del solver existente sin alterarlos.

Única salida persistente correcta: resultados/seleccion_trayectoria_fallo/
<UTC_UUID>/informe.docx. Resultados y registro de búsqueda permanecen en memoria.
PNG propios se borran exclusivamente después de verificar íntegramente el Word.
Si falla el informe se conserva la evidencia disponible; nunca se borra un run
anterior. Exit 0: ejecución/informe comprobados (puede no haber candidata apta);
1: error, estado no concluyente o informe fallido; 2: argumentos inválidos.
--autotest utiliza directorios temporales y no deja resultados persistentes.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal as D
from functools import cmp_to_key
import hashlib
import importlib.metadata
import importlib.util
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from unittest.mock import patch
from zipfile import ZipFile


RAIZ = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent / 'resultados' / 'seleccion_trayectoria_fallo'
EPS = D('.01')
DELTA = D('.01')
TOL = 1e-6
SPREAD, PASO, PUNTO = D('.00012'), D('.00100'), D('.00001')
MAX_LOTES = D('.10')
LIMITES = dict(matriz=96, busqueda=192, vecindad=120, repeticion=48, validacion=24)
SEMILLAS = tuple(map(D, ('-32', '-12', '-2', '-1', '-.5', '0', '1', '2', '4', '8', '16')))
UNIDADES = 'lotes × puntos internos; punto = 0.00001; no moneda de cuenta'


@dataclass(frozen=True)
class Escenario:
    id: str
    titulo: str
    patron: str
    estado: str = 'S0'

    @property
    def movimientos(self):
        return tuple(1 if s == '+' else -1 for s in self.patron)


ESCENARIOS = (
    Escenario('01', 'Tendencia alcista sin previas', '+++++'),
    Escenario('02', 'Tendencia bajista sin previas', '-----'),
    Escenario('03', 'Alternancia desde subida sin previas', '+-+-+'),
    Escenario('04', 'Alternancia desde bajada sin previas', '-+-+-'),
    Escenario('05', 'Camino mixto sin previas', '++-+-'),
    Escenario('06', 'Camino mixto con compra anterior', '++-+-', 'SB'),
    Escenario('07', 'Camino mixto con venta anterior', '++-+-', 'SS'),
    Escenario('08', 'Camino mixto con historial y cierre parcial', '++-+-', 'SH'),
)
VALIDACION = (
    Escenario('V01', 'Tres subidas y reversión sin previas', '+++--'),
    Escenario('V02', 'Tres bajadas y reversión sin previas', '---++'),
    Escenario('V03', 'Reversión doble con compra anterior', '+--++', 'SB'),
    Escenario('V04', 'Reversión doble con venta anterior', '-++--', 'SS'),
    Escenario('V05', 'Recuperación con historial mixto', '--+++', 'SH'),
    Escenario('V06', 'Retroceso y recuperación con historial', '++--+', 'SH'),
    Escenario('V07', 'Tendencia bajista con compra anterior', '-----', 'SB'),
    Escenario('V08', 'Tendencia alcista con venta anterior', '+++++', 'SS'),
)


def vector(*valores):
    return tuple(D(str(v)) for v in valores)


TRAYECTORIAS = {
    'T00': vector(-12, -12, -12, -12, -12),
    'T01': vector(-2, -2, -2, -2, -2),
    'T02': vector(-1, -1, -1, -1, -1),
    'T03': vector(-1, 1, 3, 5, 7),
    'T04': vector(-1, 0, 0, 0, 0),
    'T05': (-D(2), EPS, EPS, EPS, EPS),
    'T06': (-D(1), EPS, EPS, EPS, EPS),
    'T07': (-D('.5'), EPS, EPS, EPS, EPS),
    'T08': (D(0), EPS, EPS, EPS, EPS),
    'T09': vector(-1, .5, .5, .5, .5),
    'T10': vector(-1, 1, 1, 1, 1),
    'T11': vector(-1, .5, 1, 1.5, 2),
}
DESCRIPCIONES = (
    'Referencia histórica; no garantiza protección posterior positiva.',
    'Suelo constante -2 del propietario.', 'Suelo constante -1 del propietario.',
    'Rampa exigente del propietario.', 'Cero posterior del propietario: cero no es positivo.',
    'Protección -2 y positividad posterior mínima.', 'Protección -1 y positividad posterior mínima.',
    'Protección -0.5 y positividad posterior mínima.', 'Suelo inicial cero y posterior positivo.',
    'Colchón posterior constante 0.5.', 'Colchón posterior constante 1.', 'Rampa positiva suave.',
)


def cargar_modulo(nombre, ruta):
    """Imports por ruta conocidos; sin modificar sys.path ni ejecutar un main."""
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def cargar_dependencias():
    global plt, Document, Inches, Mm, Pt, Price, Market, AdaptadorLP
    global DifferencesSolver, Estrategia, ObjetivoEquity, ForexDrawing, pywraplp
    global previo, observador, auditor
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from docx import Document
    from docx.shared import Inches, Mm, Pt
    from common.price import Price
    from market.market import Market
    from mcpa.adaptador_lp import AdaptadorLP
    from lp_model.differences_solver import DifferencesSolver
    from lp_model.differences_solver_estrategias import (
        EstrategiaMaximizarEquityConTrayectoriaFallo as Estrategia, ObjetivoEquity)
    from drawing.forex_drawing import ForexDrawing
    from ortools.linear_solver import pywraplp
    previo = cargar_modulo('_experimentos_006c_utilidades', Path(__file__).with_name(
        'experimentos_max_equity_trayectoria_fallo.py'))
    # La utilidad serializar es perezosa: enlazar solo su tipo Price evita
    # invocar el cargador anterior, que importa controladores y ambos solvers.
    previo.Price = Price
    for nombre in ('auditoria_soluciones', 'test_equivalencia_modelos',
                   'test_estrategia_maximizar_equity_con_trayectoria_fallo'):
        cargar_modulo(nombre, RAIZ / 'tests' / 'differences_solver' / (nombre + '.py'))
    observador = sys.modules['test_equivalencia_modelos']
    auditor = sys.modules['test_estrategia_maximizar_equity_con_trayectoria_fallo']


def exigir(condicion, mensaje):
    # Las puertas de validación/limpieza también funcionan con python -O.
    if not condicion:
        raise AssertionError(mensaje)


def cotizacion(bid):
    return Price(bid=D(str(bid)), ask=D(str(bid)) + SPREAD)


def preparar(escenario):
    """Reproduce los fixtures congelados directamente, sin controlador alguno."""
    market = Market()
    t = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    historial = []
    if escenario.estado in ('SB', 'SH'):
        lotes = D('.03') if escenario.estado == 'SH' else D('.02')
        compra = market.open_buy(cotizacion('1.24938'), lotes, t)
        historial.append(('abrir BUY', compra.ticket, str(lotes), 'ask 1.24950', t.isoformat()))
    if escenario.estado in ('SS', 'SH'):
        venta = market.open_sell(cotizacion('1.25050'), D('.03'), t.replace(minute=1))
        historial.append(('abrir SELL', venta.ticket, '.03', 'bid 1.25050', t.replace(minute=1).isoformat()))
    if escenario.estado == 'SH':
        market.close_position(compra.ticket, cotizacion('1.24980'), t.replace(minute=2), D('.01'))
        historial.append(('cerrar BUY parcial', compra.ticket, '.01', 'bid 1.24980', t.replace(minute=2).isoformat()))
    p0 = cotizacion('1.25000')
    aciertos, fallos, anterior = [], [], p0
    for movimiento in escenario.movimientos:
        actual = cotizacion(anterior.bid + PASO * movimiento)
        fallo = cotizacion(2 * anterior.bid - actual.bid)
        aciertos.append(actual)
        fallos.append(fallo)
        anterior = actual
    exigir(len(aciertos) == 5, 'N debe ser 5')
    previas = [p for _, p in AdaptadorLP.traducir(market.positions_open)]
    modelo = DifferencesSolver(spread=SPREAD, estrategia=Estrategia(ObjetivoEquity.SUMA_PONDERADA),
                               pip_size=PUNTO, lots_max=float(MAX_LOTES), solver_name='SCIP')
    modelo.set_precio_inicial(p0)
    modelo.set_precios(aciertos, fallos)
    modelo.add_posiciones_pasadas(previas)
    eq0 = market.eq_real(p0)
    exigir(eq0 == D(dict(S0='0', SB='1.00', SS='1.14', SH='2.44')[escenario.estado]), 'EQ inicial distinta')
    exigir(market.bn_acumulado == (D('.30') if escenario.estado == 'SH' else 0), 'BN inicial distinto')
    entrada = dict(escenario=asdict(escenario), t0=t.replace(minute=3).isoformat(),
                   precio_inicial=previo.serializar(p0), precios_acierto=[previo.serializar(p) for p in aciertos],
                   precios_fallo=[previo.serializar(p) for p in fallos], historial=historial,
                   posiciones_previas=[dict(ticket=p.ticket, tipo=type(p).__name__, apertura=str(p.open),
                                             lotes=p.lots_max) for p in previas],
                   bn_historico=str(market.bn_acumulado), eq_inicial=str(eq0), trayectoria_acierto=None)
    return modelo, entrada, float(market.bn_acumulado)


def centesimas(valor):
    """Solo estos fixtures: puntos enteros × lotes .01 producen EQ centesimal.

    El auditor comprueba lotes/precios y reconstruye los eventos. Exigir cercanía
    a la rejilla evita que redondear oculte una desviación. Se conserva el crudo.
    """
    exacto = D(str(round(valor, 2))).quantize(EPS)
    exigir(abs(float(exacto) - valor) <= TOL, f'EQ fuera de rejilla: {valor!r}')
    return exacto


def evaluar_numeros(eqf, pisos):
    exactos = tuple(centesimas(v) for v in eqf)
    suelos = all(e >= p for e, p in zip(exactos, pisos))
    positivo = min(exactos[1:]) >= EPS
    return dict(eqf_exacto=exactos, suelo_ok=suelos, positivo=positivo,
                elegible=suelos and positivo, eqf1=float(exactos[0]),
                posterior=float(min(exactos[1:])), k1_minimo=exactos[0] == min(exactos))


def agregado(filas, cantidad):
    optimas = sum(r['status'] == 'OPTIMAL' and r['auditado'] for r in filas)
    aptas = sum(r.get('elegible', False) for r in filas)
    numericas = [r for r in filas if r.get('eqf')]
    return dict(elegible=len(filas) == cantidad and aptas == cantidad,
                optimas=optimas, aptas=aptas, total=len(filas),
                w1=min((r['eqf1'] for r in numericas), default=None),
                media=sum(r['eqf1'] for r in numericas) / len(numericas) if numericas else None,
                posterior=min((r['posterior'] for r in numericas), default=None),
                holgura=min((eq-float(p) for r in numericas for eq,p in zip(r['eqf'],r['tf'])),default=None),
                j_medio=sum(r['j'] for r in numericas) / len(numericas) if numericas else None)


def comparar_grupos(a, b):
    """Orden lexicográfico con tolerancia; solo recibe candidatas elegibles."""
    for campo in ('w1', 'posterior', 'j_medio'):
        diferencia = a['resumen'][campo] - b['resumen'][campo]
        if abs(diferencia) > TOL:
            return -1 if diferencia > 0 else 1
    simple_a = len(set(a['tf'][1:])) == 1
    simple_b = len(set(b['tf'][1:])) == 1
    if simple_a != simple_b:
        return -1 if simple_a else 1
    return (a['id'] > b['id']) - (a['id'] < b['id'])


def clasificar(grupos):
    aptos = [g for g in grupos if g['resumen']['elegible']]
    ranking = sorted(aptos, key=cmp_to_key(comparar_grupos))
    for g in grupos:
        g['pareto'] = g in aptos and not any(
            all(o['resumen'][c] >= g['resumen'][c] - TOL for c in ('w1', 'posterior', 'j_medio'))
            and any(o['resumen'][c] > g['resumen'][c] + TOL for c in ('w1', 'posterior', 'j_medio'))
            for o in aptos if o is not g)
    return ranking


def estado_conjunto(filas):
    # Una sola infactibilidad certifica la conjunción imposible; no convierte
    # los demás errores en INFEASIBLE ni los elimina del registro individual.
    if any(r['status'] == 'INFEASIBLE' for r in filas):
        return 'INFEASIBLE'
    if all(r['status'] == 'OPTIMAL' and r['auditado'] for r in filas):
        return 'FACTIBLE'
    return 'NO_CONCLUYENTE'


def bisecar(inferior, superior, probar, iteraciones=13):
    """Requiere extremos certificados. Nunca trata desconocido como imposible."""
    estado = 'CERTIFICADO'
    for _ in range(iteraciones):
        if superior - inferior <= DELTA:
            break
        medio = ((inferior + superior) / (2 * DELTA)).to_integral_value(rounding='ROUND_FLOOR') * DELTA
        if medio <= inferior:
            break
        respuesta = probar(medio)
        if respuesta == 'FACTIBLE':
            inferior = medio
        elif respuesta == 'INFEASIBLE':
            superior = medio
        else:
            estado = 'NO_CONCLUYENTE'
            break
    if superior - inferior > DELTA and estado == 'CERTIFICADO':
        estado = 'PRESUPUESTO_AGOTADO'
    return dict(inferior=inferior, superior=superior, anchura=superior-inferior, estado=estado)


class Bateria:
    def __init__(self):
        self.registros, self.cache, self.vivos = [], {}, {}
        self.grupos, self.sondas = {}, []
        self.solves = 0
        self.consumo = dict.fromkeys(LIMITES, 0)

    def resolver(self, escenario, tf, etiqueta, fase, nueva=False):
        clave = (escenario, tf)
        if not nueva and clave in self.cache:
            return self.cache[clave]
        exigir(self.consumo[fase] < LIMITES[fase], f'Presupuesto agotado: {fase}')
        r = dict(id=f'R{len(self.registros)+1:04d}', escenario=escenario.id, titulo=escenario.titulo,
                 trayectoria=etiqueta, tf=tf, fase=fase, status='ERROR', auditado=False,
                 elegible=False, errores=[], grafico=None, invocaciones=0)
        inicio = time.perf_counter()
        try:
            modelo, entrada, bn = preparar(escenario)
            r['entrada'] = entrada
            r['entrada']['trayectoria_fallo'] = tuple(map(float, tf))
            solve_real = pywraplp.Solver.Solve
            def contar(lp, *args, **kwargs):
                exigir(self.consumo[fase] < LIMITES[fase], 'Límite de solves')
                self.solves += 1
                self.consumo[fase] += 1
                r['invocaciones'] += 1
                return solve_real(lp, *args, **kwargs)
            with patch.object(pywraplp.Solver, 'Solve', contar):
                registro = observador.resolver_observando(modelo, bn, ta=None, tf=list(map(float, tf)))
            ctx = registro['ctx']
            nombres = {getattr(pywraplp.Solver, s): s for s in
                       ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNBOUNDED', 'ABNORMAL', 'NOT_SOLVED')}
            r.update(status=nombres.get(registro['status'], str(registro['status'])),
                     backend=ctx.lp.SolverVersion(), variables=ctx.lp.NumVariables(),
                     restricciones=ctx.lp.NumConstraints(), uso=dict(modelo._estrategia.uso_trayectorias))
            if registro['par'] is not None:
                problema, resultado = registro['par']
                r.update(j=ctx.lp.Objective().Value(), cota=ctx.lp.Objective().BestBound(),
                         nodos=[dict(k=k, s=s, pl=ctx.PL[key].solution_value(),
                                     bn=ctx.BN[key].solution_value(), eq=ctx.EQ[key].solution_value())
                                for k, s, key in [(0, None, 0)] +
                                [(k, s, (k, s)) for k in range(1, 6) for s in ('a', 'f')]],
                         eqf=[ctx.EQ[k, 'f'].solution_value() for k in range(1, 6)],
                         eqa=[ctx.EQ[k, 'a'].solution_value() for k in range(1, 6)],
                         operaciones=previo.serializar(resultado.posiciones),
                         decisiones=previo.decisiones_comunes(ctx))
                r.update(evaluar_numeros(r['eqf'], tf))
                magnitudes = {(n['k'], n['s']): replace(resultado.magnitudes[n['k'], n['s']],
                    pl=n['pl'], bn=n['bn'], eq=n['eq'], eq_sin_redondear=n['eq'])
                    for n in r['nodos'] if n['k']}
                raiz = r['nodos'][0]
                self.vivos[r['id']] = (problema, replace(resultado, magnitudes=magnitudes,
                    pl0=raiz['pl'], bn0=raiz['bn'], eq0=raiz['eq']))
            if r['status'] == 'OPTIMAL':
                auditor.TestEstrategiaEquity().comprobar(modelo, registro, bn,
                    ObjetivoEquity.SUMA_PONDERADA, list(map(float, tf)))
                exigir(ctx.lp.VerifySolution(TOL, False), 'VerifySolution ha fallado')
                exigir(registro['argumentos']['trayectoria_acierto'] is None, 'Ta debe conservar None')
                exigir(registro['par'][0].trayectoria_acierto is None, 'DTO Ta debe conservar None')
                exigir(r['suelo_ok'], 'Suelo no satisfecho en rejilla acreditada')
                r['auditado'] = True
            else:
                r['elegible'] = False
        except Exception:
            r['elegible'] = False
            r['errores'].append(traceback.format_exc())
        r['segundos'] = time.perf_counter() - inicio
        self.registros.append(r)
        if r['auditado'] or (r['status'] == 'INFEASIBLE' and not r['errores']):
            self.cache[clave] = r
        print(f"{r['id']} {fase} {escenario.id}/{etiqueta}: {r['status']} "
              f"EQf1={r.get('eqf1')} posterior={r.get('posterior')} apta={r['elegible']}", flush=True)
        return r

    def evaluar(self, tf, etiqueta, escenarios, fase, nueva=False):
        filas = [self.resolver(e, tf, etiqueta, fase, nueva) for e in escenarios]
        return dict(id=etiqueta, tf=tf, filas=filas, resumen=agregado(filas, len(escenarios)))

    def candidata(self, tf, etiqueta, escenarios, fase):
        # Los alias de una sonda no alteran las identidades T00…T11 del catálogo.
        if tf not in self.grupos:
            self.grupos[tf] = self.evaluar(tf, etiqueta, escenarios, fase)
        return self.grupos[tf]

    def buscar(self, escenarios):
        def probar(x):
            tf = (x, EPS, EPS, EPS, EPS)
            antes = self.solves
            g = self.candidata(tf, f'B{len(self.sondas)+1:02d}', escenarios, 'busqueda')
            estado = estado_conjunto(g['filas'])
            self.sondas.append(dict(x=x, tf=tf, candidata=g['id'], estado=estado,
                resoluciones=self.solves-antes, registros=[r['id'] for r in g['filas']],
                estados=[r['status'] for r in g['filas']], resumen=g['resumen'].copy()))
            return estado
        respuestas = {x: probar(x) for x in SEMILLAS}
        factibles = [x for x, s in respuestas.items() if s == 'FACTIBLE']
        imposibles = [x for x, s in respuestas.items() if s == 'INFEASIBLE']
        # Contradicciones de monotonicidad se declaran; no se fabrica una frontera.
        if factibles and imposibles and min(imposibles) < max(factibles):
            return dict(estado='CONTRADICCION_MONOTONICIDAD', inferior=None, superior=None)
        if not factibles:
            return dict(estado='SIN_EXTREMO_FACTIBLE', inferior=None,
                        superior=min(imposibles) if imposibles else None)
        inferior = max(factibles)
        superiores = [x for x in imposibles if x > inferior]
        if not superiores:
            return dict(estado='SIN_EXTREMO_INFACTIBLE', inferior=inferior, superior=None)
        return bisecar(inferior, min(superiores), probar)


def cotas_primernodo():
    """Cotas conservadoras independientes, sin construir ni optimizar otro modelo.

    En f1 no hay aperturas propias (hoja). Las aperturas raíz tienen .10 lotes
    por lado. Las previas pueden cerrarse en raíz o f1; sus contribuciones son
    combinaciones convexas de esos dos beneficios. Las cotas ignoran otras
    restricciones, por lo que acotan también el conjunto factible real.
    """
    cotas = []
    for e in ESCENARIOS:
        modelo, entrada, bn = preparar(e)
        p0, pf = modelo._precio_inicial, modelo._precios_fallo[0]
        ganancias = ((pf.bid-p0.ask)/PUNTO, (p0.bid-pf.ask)/PUNTO)
        inferior = D(str(bn)) + sum((min(D(0), MAX_LOTES*g) for g in ganancias), D(0))
        superior = D(str(bn)) + sum((max(D(0), MAX_LOTES*g) for g in ganancias), D(0))
        for p in entrada['posiciones_previas']:
            apertura, lotes = D(p['apertura']), D(str(p['lotes']))
            beneficios = ([(c.bid-apertura)/PUNTO for c in (p0, pf)] if p['tipo'] == 'CompraPasada'
                          else [(apertura-c.ask)/PUNTO for c in (p0, pf)])
            inferior += lotes * min(beneficios)
            superior += lotes * max(beneficios)
        cotas.append((e.id, inferior, superior))
    exigir(SEMILLAS[0] < min(c[1] for c in cotas), 'Extremo inferior no inactivo')
    exigir(SEMILLAS[-1] > min(c[2] for c in cotas), 'Extremo superior no excede cota común')
    return cotas


def texto(valor):
    return '-' if valor is None else str(valor)


def bloques_informe(datos):
    """Contenido único en memoria para escritura y contraste independiente."""
    b = []
    def h(n, s): b.append(('h', n, s))
    def p(s): b.append(('p', str(s)))
    def tabla(c, f): b.append(('table', list(c), [[texto(v) for v in fila] for fila in f]))
    def notas(titulo='Comentarios del usuario'):
        h(4, titulo)
        b.append(('comment',))
    bateria, ranking = datos['bateria'], datos['ranking']
    ganador = ranking[0] if ranking else None
    h(1, 'Selección experimental de la trayectoria de fallo')
    p(f"SPEC-006D v0.2 · Ejecución {datos['id']} · {datos['inicio']}")
    h(2, 'Ficha de decisión')
    if not datos['completa']:
        p('Ejecución filtrada: no permite seleccionar una trayectoria común global ni validar su generalización.')
    elif ganador:
        p(f"Mejor trayectoria observada en selección: {ganador['id']} = {ganador['tf']}. "
          f"Peor EQf(1)={ganador['resumen']['w1']}; mínimo posterior={ganador['resumen']['posterior']}; "
          f"J medio={ganador['resumen']['j_medio']}. La frontera del suelo y este ranking no son equivalentes.")
        limitantes = [r for r in ganador['filas'] if abs(r['eqf1']-ganador['resumen']['w1']) <= TOL]
        for r in limitantes:
            activos = [k for k, (eq, t) in enumerate(zip(r['eqf'], r['tf']), 1) if abs(eq-float(t)) <= TOL]
            p(f"Escenario limitante {r['escenario']} — {r['titulo']}; suelos activos k={activos}. "
              'No se atribuye causalidad a otras restricciones sin análisis adicional.')
    else:
        p('No se ha encontrado ninguna trayectoria elegible en todos los escenarios de selección. '
          'No se relaja la positividad ni se adopta un valor predeterminado.')
    p('Criterio: óptimo auditado, todos los suelos cumplidos y EQf(k)≥0.01 para k=2…5; '
      'maximizar mínimo EQf(1), desempatar por mínimo posterior, J medio y cola constante. '
      'Diferencias ≤1e-6 se tratan como empate. Unidades: ' + UNIDADES + '.')
    p('Frontera de la familia (x,ε,ε,ε,ε): ' + str(datos['busqueda']))
    p('La frontera acota el mayor suelo inicial común dentro de esa familia; no demuestra que '
      'todos los EQf(1) sean x ni un óptimo universal de trayectorias. La clasificación usa EQf observado.')
    referencias = [g for g in bateria.grupos.values() if g['id'] in ('T00','T01','T02','T03','T04')]
    comparados = referencias + ([ganador] if ganador and ganador not in referencias else [])
    tabla(['Candidata','Tf','Óptimas/total','Elegibles/total','Peor EQf1','Media EQf1','Mínimo posterior','J medio','Holgura mínima'],
          [[g['id'],g['tf'],f"{g['resumen']['optimas']}/{g['resumen']['total']}",
            f"{g['resumen']['aptas']}/{g['resumen']['total']}",g['resumen']['w1'],g['resumen']['media'],
            g['resumen']['posterior'],g['resumen']['j_medio'],g['resumen']['holgura']] for g in comparados])
    p('Validación reservada: ' + datos['conclusion_validacion'])
    p('Repeticiones: ' + datos['conclusion_repeticiones'])
    p(f"Resoluciones reales={bateria.solves}; presupuesto máximo={sum(LIMITES.values())}; "
      f"consumo por fase={bateria.consumo}. Figuras previstas={len(datos['figuras'])}. "
      f"Errores/estados no concluyentes={len(datos['incidencias'])}.")
    notas('Decisión del propietario')
    h(2, 'Alcance, contratos y configuración')
    p('Experimentos congelados con datos sintéticos, N=5, exclusivamente DifferencesSolver/SCIP y '
      'EstrategiaMaximizarEquityConTrayectoriaFallo/SUMA_PONDERADA. J=5EQa(1)+4EQa(2)+3EQa(3)+2EQa(4)+EQa(5). '
      'Se impone EQf(k)≥Tf(k), k=1…5. El objetivo interno permanece inalterado. '
      'No se ejecuta, diseña ni modifica el backtest, ni se cambian valores predeterminados de otros módulos.')
    p('Ta=None: ausencia (-), aunque la estrategia declara a ignorada. Tf es un vector explícito de floats '
      'finitos de longitud 5; sus ceros son valores presentes. Ausencia, cero e ignorada son estados distintos. '
      'No se inventan gráficos de casos sin solución.')
    p('Bid inicial 1.25000; ask 1.25012; spread 0.00012; paso de precio 0.00100; punto 0.00001; '
      'lotes .01 hasta .10 por apertura; cierre hoja completo. Fallo bid=2×bid acierto anterior−bid acierto actual; '
      'ask=bid+spread. Cada resolución usa estado nuevo, sin transferir decisiones.')
    p('SCIP conserva sus parámetros existentes: presolving/donotmultaggr=TRUE, limits/gap=0, limits/absgap=0. '
      'No se cambian tolerancias del modelo ni se añaden límites de tiempo. Auditoría: estado OPTIMAL, '
      'objetivo/cota coincidentes a 1e-6, VerifySolution y reconstrucción independiente por eventos del auditor existente. '
      'Lotes se comprueban a 1e-8. Datos en puntos enteros y lotes centesimales acreditan EQ en centésimas; '
      'se conserva el crudo y solo se usa la rejilla si su diferencia es ≤1e-6. Así ε=.01 supera la tolerancia y cero sigue siendo cero.')
    h(3, 'Origen del valor -12')
    p('Evidencia: experimentos_max_equity_trayectoria_fallo.py:74 define piso=-12.00; '
      'CATALOGO (líneas 89–115) lo hereda para EXP-01…08. EXP-09…12 usan -5.60, -5.16, 9.00 y 15.00. '
      'SPEC-006C, línea 54, dejó valores concretos pendientes de propuesta. No consta motivación de -12 '
      'en las fuentes inspeccionadas. git log --all -- rutas no devuelve commits de estos archivos, '
      'que están sin versionar: no se puede atribuir autoría o una elección matemática óptima. '
      'El testigo de cerrar previas en raíz y no abrir hace factible ese suelo en los ocho casos, '
      'pero no justifica su optimalidad ni positividad posterior. T00 es referencia, no un valor universal.')
    tabla(['Escenario','Descripción','Patrón','Estado','Uso'],
          [[e.id,e.titulo,e.patron,e.estado,'selección'] for e in datos['escenarios']] +
          [[e.id,e.titulo,e.patron,e.estado,'reservado; sin ajuste'] for e in VALIDACION])
    p('S0: sin previas, BN=0, EQ inicial=0. SB: BUY .02 a ask 1.24950, BN=0, EQ=1.00. '
      'SS: SELL .03 a bid 1.25050, BN=0, EQ=1.14. SH: BUY original .03 a ask 1.24950; '
      'cierre .01 a bid 1.24980 realizado antes del experimento, BN=.30; BUY residual .02 y SELL .03 '
      'a bid 1.25050; EQ inicial=2.44. Aperturas 2026-01-05 09:00/09:01 UTC, cierre 09:02, t0 09:03.')
    tabla(['ID','Tf','Descripción'], [[t,tf,DESCRIPCIONES[int(t[1:])]] for t,tf in TRAYECTORIAS.items()])
    h(2, 'Resultados globales de la matriz explícita')
    tabla(['Registro','Escenario','Trayectoria','Estado','EQf1','Mínimo posterior','EQf crudo completo','J','Elegible'],
          [[r['id'],r['escenario'],r['trayectoria'],r['status'],r.get('eqf1'),r.get('posterior'),
            r.get('eqf'),r.get('j'),r['elegible']] for r in datos['matriz']])
    h(2, 'Clasificación agregada y alternativas')
    ordenados = ranking + [g for g in bateria.grupos.values() if g not in ranking]
    tabla(['Puesto','ID','Tf','Apta conjunta','Óptimas','Elegibles','W1','Media EQf1','Mínimo posterior','J medio','Pareto'],
          [[ranking.index(g)+1 if g in ranking else '-',g['id'],g['tf'],g['resumen']['elegible'],
            g['resumen']['optimas'],g['resumen']['aptas'],g['resumen']['w1'],g['resumen']['media'],
            g['resumen']['posterior'],g['resumen']['j_medio'],g.get('pareto',False)] for g in ordenados])
    if ganador:
        tabla(['Alternativa no dominada','ΔW1 frente ganadora','Δmínimo posterior','ΔJ medio'],
              [[g['id'],g['resumen']['w1']-ganador['resumen']['w1'],
                g['resumen']['posterior']-ganador['resumen']['posterior'],
                g['resumen']['j_medio']-ganador['resumen']['j_medio']]
               for g in ordenados if g.get('pareto')])
    h(2, 'Búsqueda automática: certificados y presupuesto')
    p('Semillas: '+str(SEMILLAS)+'. Bisección discreta, δ=.01, máximo trece iteraciones; '
      'la factibilidad es monótona porque cambiar x solo cambia EQf(1)≥x. '
      'INFEASIBLE es un estado del solver, distinto de FEASIBLE, NOT_SOLVED y ERROR. '
      'Una sonda conjunta imposible puede contener otros estados, todos se conservan. '
      'La caché solo reutiliza entradas idénticas con solución auditada o estado INFEASIBLE sin errores.')
    tabla(['Escenario','Cota inferior EQf1','Cota superior EQf1'],datos['cotas'])
    p('Las cotas suman extremos de beneficios de aperturas raíz (0…0.10 por lado) y previas '
      '(cierre en raíz o f1), más BN histórico. f1 es hoja sin aperturas propias. Son cotas '
      'conservadoras: -32 deja inactivo el suelo inicial en selección y 16 excede una cota '
      'superior de algún escenario. No prueban por sí solas factibilidad del resto de suelos.')
    tabla(['Sonda','x','Candidata/alias','Estado conjunto','Estados por escenario','Registros','Solves nuevos','W1','Posterior','J medio'],
          [[i,s['x'],s['candidata'],s['estado'],s['estados'],s['registros'],s['resoluciones'],
            s['resumen']['w1'],s['resumen']['posterior'],s['resumen']['j_medio']]
           for i,s in enumerate(bateria.sondas,1)])
    p('Intervalo final: '+str(datos['busqueda']))
    p('Vecindad: x*, x*−.01 y x*−.10; colas ε, .5, 1, 2 y rampa (.5,1,1.5,2). '
      'Las alternativas se clasifican por EQf real, no por x. No se dibuja cada sonda de '
      'bisección; sus valores y operaciones constan en el registro numérico completo. '
      'Los gráficos corresponden a matriz explícita, finalistas repetidos y validación con solución.')
    h(2, 'Repeticiones y validación independiente')
    p(datos['conclusion_repeticiones'])
    tabla(['Candidata','Repetición','Registros','Óptimas','Elegibles','W1','Posterior','J medio'],
          [[g['id'],g['repeticion'],[r['id'] for r in g['filas']],g['resumen']['optimas'],
            g['resumen']['aptas'],g['resumen']['w1'],g['resumen']['posterior'],g['resumen']['j_medio']]
           for g in datos['repeticiones']])
    p(datos['conclusion_validacion'])
    tabla(['Candidata','Registros reservados','Óptimas','Elegibles','W1','Posterior','J medio'],
          [[g['id'],[r['id'] for r in g['filas']],g['resumen']['optimas'],g['resumen']['aptas'],
            g['resumen']['w1'],g['resumen']['posterior'],g['resumen']['j_medio']] for g in datos['validaciones']])
    h(2, 'Experimentos numerados: datos, resultados y gráficos')
    for e in datos['escenarios']:
        b.append(('break',))
        h(2, f'Experimento {e.id} — {e.titulo}')
        filas = [r for r in datos['matriz'] if r['escenario'] == e.id]
        if filas and 'entrada' in filas[0]:
            tabla(['Campo','Tipo','Valor exacto'],list(previo.detalle_exacto(filas[0]['entrada'])))
        for r in filas:
            h(3, f"Experimento {e.id}.{r['trayectoria']} — {DESCRIPCIONES[int(r['trayectoria'][1:])]}")
            detalle_resultado(b, r, notas, tabla, p)
    extras = [r for r in datos['figuras'] if r not in datos['matriz']]
    h(2, 'Figuras adicionales de finalistas y validación')
    for r in extras:
        h(3, f"Experimento {r['escenario']}.{r['trayectoria']} — {r['fase']} — {r['id']}")
        detalle_resultado(b, r, notas, tabla, p)
    h(2, 'Registro numérico completo de todas las resoluciones')
    p('Cada resolución real tiene identificador único. Los alias de caché remiten a ese identificador. '
      'PL, BN son locales al nodo; EQ acumula el BN de la ruta y el histórico. Cierres en ramas '
      'alternativas son contingentes; no se suman entre rutas. Se incluyen valores crudos y decisiones '
      'también de sondas internas, sin gráficos repetidos ni archivos auxiliares.')
    for r in bateria.registros:
        h(3, f"Registro {r['id']} — {r['escenario']}/{r['trayectoria']} — {r['fase']}")
        tabla(['Campo','Tipo','Valor exacto'],list(previo.detalle_exacto(
            {k:v for k,v in r.items() if k not in ('entrada','grafico','grafico_sha256','grafico_dimensiones')})))
    h(2, 'Cobertura, limitaciones y conclusión técnica')
    p(f"Matriz ejecutada={len(datos['matriz'])}; resoluciones reales={bateria.solves}; "
      f"registros={len(bateria.registros)}; consumo={bateria.consumo}; límites={LIMITES}; "
      f"figuras previstas e incrustadas={len(datos['figuras'])}.")
    tabla(['Incidencias'],[[s] for s in datos['incidencias']])
    p('Resultados de escenarios sintéticos fijados; sin cobertura probabilística ni garantía sobre '
      'mercados reales. Ocho escenarios reservados no prueban generalización universal. Las '
      'repeticiones observan las soluciones devueltas por SCIP; no enumeran ni certifican todos '
      'los óptimos alternativos. El ranking no prueba optimalidad global fuera de las familias '
      'y valores estudiados. Un suelo negativo no obliga EQ negativo; uno cero no exige EQ positivo. '
      'Se comprueba k=1 mínimo en cada solución, sin imponerlo ni asumirlo.')
    if ganador:
        p(f"Conclusión de selección: {ganador['id']} {ganador['tf']} es la mejor observada bajo el "
          'criterio aprobado en selección. '+datos['conclusion_validacion']+' '+datos['conclusion_repeticiones'])
    else:
        p('Conclusión: no hay candidata común que cumpla en el conjunto ejecutado. '
          'La evidencia no permite recomendar una trayectoria conforme a los requisitos.')
    p('Verificación automatizada: contenido completo de tablas/párrafos, títulos nativos, comentarios '
      'vacíos, cobertura de figuras, relaciones incrustadas, hashes y contenedor ZIP. La integridad '
      'no sustituye la revisión visual de paginación. Los PNG se eliminan únicamente tras superar '
      'esta verificación; se preservan otros informes y cualquier diagnóstico en caso de fallo.')
    h(2, 'Trazabilidad y reproducción')
    tabla(['Campo','Tipo','Valor exacto'],list(previo.detalle_exacto(datos['metadatos'])))
    notas('Observaciones generales del usuario')
    return b


def detalle_resultado(b, r, notas, tabla, p):
    p(f"{r['id']}: {r['status']}; auditado={r['auditado']}; elegible={r['elegible']}; "
      f"J={r.get('j')}; cota={r.get('cota')}; Tf={r['tf']}; k1 mínimo={r.get('k1_minimo')}.")
    if r.get('nodos'):
        tabla(['Nodo','PL crudo','BN local crudo','EQ crudo','Tf','Holgura EQf−Tf'],
              [[str(n['k'])+(n['s'] or ''),n['pl'],n['bn'],n['eq'],
                r['tf'][n['k']-1] if n['s']=='f' else None,
                n['eq']-float(r['tf'][n['k']-1]) if n['s']=='f' else None] for n in r['nodos']])
        operaciones = []
        for i, pos in enumerate(r['operaciones'],1):
            operaciones.append([i,pos['tipo'],pos['instante_apertura'],pos['escenario_apertura'],
                                pos['precio_apertura'],pos['lotes_apertura'],'previa' if pos['instante_apertura']==-1 else 'apertura'])
            for c in pos['cierres']:
                operaciones.append([i,pos['tipo'],c['instante'],c['escenario'],c['precio_cierre'],c['lotes'],'cierre'])
        tabla(['Posición','Lado','k','Rama','Precio','Lotes','Evento'],operaciones)
    for error in r['errores']:
        p(error)
    if r.get('grafico'):
        b.append(('image',r['grafico'],f"Figura {r['id']} — {r['escenario']}/{r['trayectoria']} — {r['fase']}"))
    else:
        p('Sin figura: no hay solución disponible.' if not r.get('eqf') else 'FALLO: solución sin figura.')
    notas()


def dibujar(r, bateria, carpeta):
    from PIL import Image
    antes = set(plt.get_fignums())
    try:
        fig = ForexDrawing().draw(*bateria.vivos[r['id']],
            titulo=f"{r['id']} · {r['escenario']} — {r['titulo']} · {r['trayectoria']}\nTf={r['tf']} · SUMA_PONDERADA",
            mostrar=False, tolerancia_equity=TOL)
        ruta = previo.ruta_imagen(carpeta, r['id'])
        fig.savefig(ruta, dpi=150)
        with Image.open(ruta) as img:
            dimensiones = img.size
            img.verify()
        exigir(min(dimensiones)>=1500, 'Resolución gráfica insuficiente')
        r.update(grafico=r['id'], grafico_sha256=hashlib.sha256(ruta.read_bytes()).hexdigest(),
                 grafico_dimensiones=dimensiones)
    finally:
        for numero in set(plt.get_fignums())-antes:
            plt.close(numero)


def escribir_word(bloques, carpeta, identificador):
    from docx.oxml import OxmlElement
    from PIL import Image
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(420), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(12)
    sec.left_margin = sec.right_margin = Mm(14)
    doc.styles['Normal'].font.name = 'Arial'
    doc.styles['Normal'].font.size = Pt(11)
    doc.core_properties.title = 'SPEC-006D v0.2 — '+identificador
    for bloque in bloques:
        tipo = bloque[0]
        if tipo == 'h': doc.add_heading(bloque[2], bloque[1])
        elif tipo == 'p': doc.add_paragraph(bloque[1])
        elif tipo == 'comment':
            for _ in range(3): doc.add_paragraph('')
        elif tipo == 'break': doc.add_page_break()
        elif tipo == 'table' and bloque[2]:
            tabla = doc.add_table(rows=1,cols=len(bloque[1]))
            tabla.style = 'Table Grid'
            tabla.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
            for c, s in zip(tabla.rows[0].cells,bloque[1]): c.text=s
            for fila in bloque[2]:
                for c, s in zip(tabla.add_row().cells,fila): c.text=s
            for fila in tabla.rows:
                for c in fila.cells:
                    for p in c.paragraphs:
                        p.paragraph_format.space_after=Pt(0)
                        for run in p.runs: run.font.size=Pt(8)
        elif tipo == 'image':
            ruta = previo.ruta_imagen(carpeta,bloque[1])
            with Image.open(ruta) as img: ancho,alto=img.size
            doc.add_page_break()
            doc.add_picture(str(ruta),width=Inches(ancho*min(15.3/ancho,9.6/alto)))
            doc.add_paragraph(bloque[2],style='Caption')
            doc.add_page_break()
    with (carpeta/'informe.docx').open('xb') as f: doc.save(f)


def verificar_word(bloques, figuras, carpeta):
    from docx.oxml.ns import qn
    from PIL import Image
    doc = Document(carpeta/'informe.docx')
    exigir(len(doc.inline_shapes)==len(figuras), 'Cobertura de imágenes incorrecta')
    for shape,r in zip(doc.inline_shapes,figuras):
        blips=shape._inline.xpath('.//a:blip')
        exigir(len(blips)==1 and blips[0].get(qn('r:link')) is None,'Imagen vinculada/ausente')
        rel=doc.part.rels[blips[0].get(qn('r:embed'))]
        exigir(not rel.is_external and rel.reltype.endswith('/image'),'Relación de imagen inválida')
        blob=rel.target_part.blob
        exigir(hashlib.sha256(blob).hexdigest()==r['grafico_sha256'],'Hash de figura incorrecto')
        exigir(previo.ruta_imagen(carpeta,r['grafico']).read_bytes()==blob,'PNG distinto del incrustado')
        with Image.open(BytesIO(blob)) as img:
            exigir(tuple(img.size)==tuple(r['grafico_dimensiones']) and min(img.size)>=1500,'Dimensiones inválidas')
            img.verify()
    with ZipFile(carpeta/'informe.docx') as z:
        exigir(z.testzip() is None,'DOCX corrupto')
        from lxml import etree
        for nombre in z.namelist():
            if nombre.endswith('.rels'):
                for rel in etree.fromstring(z.read(nombre)):
                    exigir(not(rel.get('Type','').endswith('/image') and rel.get('TargetMode')=='External'),
                           'Relación de imagen externa')
    # Comprobar orden y contenido completo, no solo la existencia de una palabra.
    parrafos=[p.text for p in doc.paragraphs]
    esperados=[]
    for b in bloques:
        if b[0]=='h': esperados.append(b[2])
        elif b[0]=='p': esperados.append(b[1])
        elif b[0]=='comment': esperados.extend(['']*3)
        elif b[0]=='break': esperados.append('')
        elif b[0]=='image': esperados.extend(['','',b[2],''])
    exigir(parrafos==esperados,'Contenido/orden de párrafos distinto del contenido en memoria')
    tablas=[b for b in bloques if b[0]=='table' and b[2]]
    exigir(len(doc.tables)==len(tablas),'Número de tablas incorrecto')
    for tabla,b in zip(doc.tables,tablas):
        exigir([[c.text for c in f.cells] for f in tabla.rows]==[b[1],*b[2]],'Datos de tabla incorrectos')
    encabezados=[p.text for p in doc.paragraphs if p.style.name.startswith('Heading')]
    exigir(encabezados==[b[2] for b in bloques if b[0]=='h'],'Títulos sin estilos nativos')
    return dict(integridad='pass',figuras=len(figuras),tablas=len(tablas))


def traza():
    fuentes=['src/lp_model','src/drawing/forex_drawing.py','src/market','src/common',
             'src/mcpa/adaptador_lp.py','tests/differences_solver','docs',
             'specs/006-differences-strategies',Path(__file__).relative_to(RAIZ).as_posix(),
             Path(__file__).with_name('experimentos_max_equity_trayectoria_fallo.py').relative_to(RAIZ).as_posix()]
    rutas=set()
    for nombre in fuentes+['AGENTS.md']:
        p=RAIZ/nombre
        rutas.update([p] if p.is_file() else (f for f in p.rglob('*') if f.is_file() and f.suffix in ('.py','.md')))
    no_versionados=previo.git('ls-files','--others','--exclude-standard','--',*fuentes).splitlines()
    return dict(commit=previo.git('rev-parse','HEAD'),status=previo.git('status','--short'),
        diff=previo.git('diff','--',*fuentes),
        fuentes_sin_versionar={p:(RAIZ/p).read_text(encoding='utf-8') for p in no_versionados if Path(p).suffix in ('.py','.md')},
        sha256={p.relative_to(RAIZ).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(rutas)},
        python=sys.version,interprete=sys.executable,
        versiones={n:importlib.metadata.version(n) for n in ('ortools','matplotlib','python-docx','Pillow','lxml')},
        comando='$env:PYTHONPATH="src"; '+subprocess.list2cmdline([sys.executable,'-B',*sys.argv]),
        datos='SINTETICO-006D-v0.2-20260105; catálogo fijo; sin muestreo; semilla backend no alterada',
        eps=str(EPS),delta=str(DELTA),limites=LIMITES,scip='presolving/donotmultaggr=TRUE; limits/gap=0; limits/absgap=0')


def ejecutar(args, base=BASE):
    exigir(Path(previo.git('rev-parse','--show-toplevel')).resolve()==RAIZ,'Raíz Git distinta')
    escenarios=tuple(e for e in ESCENARIOS if e.id in args.escenarios)
    completa=set(args.escenarios)=={e.id for e in ESCENARIOS} and set(args.trayectorias)==set(TRAYECTORIAS)
    bateria=Bateria()
    datos=dict(bateria=bateria,completa=completa,escenarios=escenarios,matriz=[],figuras=[],
               busqueda=dict(estado='NO_EJECUTADA_POR_FILTRO'),ranking=[],repeticiones=[],validaciones=[],
               conclusion_validacion='No ejecutada.',conclusion_repeticiones='No ejecutadas.',incidencias=[],
               cotas=cotas_primernodo(),metadatos=traza(),inicio=datetime.now(timezone.utc).isoformat())
    carpeta=previo.nueva_carpeta(base)
    datos['id']=carpeta.name
    print('Directorio de ejecución: '+str(carpeta),flush=True)
    for e in escenarios:
        for etiqueta,tf in TRAYECTORIAS.items():
            if etiqueta in args.trayectorias:
                datos['matriz'].append(bateria.resolver(e,tf,etiqueta,'matriz'))
    for etiqueta,tf in TRAYECTORIAS.items():
        if etiqueta in args.trayectorias:
            filas=[r for r in datos['matriz'] if r['trayectoria']==etiqueta]
            bateria.grupos[tf]=dict(id=etiqueta,tf=tf,filas=filas,resumen=agregado(filas,len(escenarios)))
    if completa:
        datos['busqueda']=bateria.buscar(escenarios)
        x=datos['busqueda'].get('inferior')
        if x is not None:
            colas=((EPS,)*4,(D('.5'),)*4,(D(1),)*4,(D(2),)*4,vector(.5,1,1.5,2))
            for i,(dx,cola) in enumerate(((dx,cola) for dx in (D(0),D('.01'),D('.10')) for cola in colas),1):
                bateria.candidata((x-dx,*cola),f'N{i:02d}',escenarios,'vecindad')
    datos['ranking']=clasificar(list(bateria.grupos.values()))
    if completa:
        # Repetir el finalista de frontera aunque el ranking observado sea otro.
        finalistas=[]
        x=datos['busqueda'].get('inferior')
        if x is not None:
            finalistas.append(bateria.grupos[(x,EPS,EPS,EPS,EPS)])
        for g in datos['ranking']:
            if g not in finalistas and len(finalistas)<3:
                finalistas.append(g)
        for g in finalistas:
            for repeticion in (1,2):
                rep=bateria.evaluar(g['tf'],g['id'],escenarios,'repeticion',nueva=True)
                rep['repeticion']=repeticion
                datos['repeticiones'].append(rep)
            datos['validaciones'].append(bateria.evaluar(g['tf'],g['id'],VALIDACION,'validacion',nueva=True))
        variaciones=[]
        for g in finalistas:
            for rep in [v for v in datos['repeticiones'] if v['tf']==g['tf']]:
                for a,b in zip(g['filas'],rep['filas']):
                    cambio=a['status']!=b['status'] or a['elegible']!=b['elegible']
                    if a.get('eqf') and b.get('eqf'):
                        cambio=cambio or any(abs(u-v)>TOL for u,v in zip(a['eqf']+a['eqa'],b['eqf']+b['eqa']))
                        cambio=cambio or set(a['decisiones'])!=set(b['decisiones']) or any(
                            abs(valor-b['decisiones'].get(clave,float('inf')))>1e-8
                            for clave,valor in a['decisiones'].items())
                    if cambio: variaciones.append(f"{g['id']}/{a['escenario']}/repetición {rep['repeticion']}")
        datos['conclusion_repeticiones']=('Variaciones observadas: '+str(variaciones) if variaciones else
            'No se observaron variaciones en estados, elegibilidad, magnitudes ni decisiones en las repeticiones ejecutadas.')
        datos['conclusion_repeticiones']+=' No se han enumerado todos los óptimos alternativos.'
        if not finalistas:
            datos['conclusion_repeticiones']='No se ejecutaron repeticiones: no hubo candidata finalista.'
        if datos['ranking']:
            ganador=datos['ranking'][0]
            val=next(v for v in datos['validaciones'] if v['tf']==ganador['tf'])
            datos['conclusion_validacion']=(f"Ganadora {ganador['id']}: {val['resumen']['aptas']}/8 escenarios reservados elegibles. "+
                ('Supera los casos reservados; alcance limitado a estos escenarios.' if val['resumen']['elegible'] else
                 'NO supera la validación completa; no se recomienda como trayectoria generalizable ni elección definitiva.'))
        else:
            datos['conclusion_validacion']='Sin candidata elegible conjunta en selección; no se declara ganadora.'
    # Figuras por solución de la matriz y de cada finalista/validación seleccionado.
    adicionales=[]
    for grupo in datos['repeticiones']:
        if grupo['repeticion']==1: adicionales.extend(grupo['filas'])
    for grupo in datos['validaciones']: adicionales.extend(grupo['filas'])
    graficables=list(datos['matriz'])+sorted(adicionales,key=lambda r:(r['escenario'],r['trayectoria'],r['id']))
    datos['figuras']=[r for r in graficables if r['id'] in bateria.vivos]
    for i,r in enumerate(datos['figuras'],1):
        print(f"Figura {i}/{len(datos['figuras'])}: {r['id']}",flush=True)
        try: dibujar(r,bateria,carpeta)
        except Exception:
            r['errores'].append(traceback.format_exc())
    datos['incidencias']=[f"{r['id']} {r['status']}: {r['errores']}" for r in bateria.registros
                         if r['errores'] or r['status'] not in ('OPTIMAL','INFEASIBLE') or
                         (r['status']=='OPTIMAL' and not r['auditado'])]
    if completa and datos['busqueda']['estado'] not in ('CERTIFICADO','SIN_EXTREMO_FACTIBLE'):
        datos['incidencias'].append('Búsqueda no concluyente: '+str(datos['busqueda']))
    print('Construyendo y verificando el único informe Word…',flush=True)
    bloques=bloques_informe(datos)
    escribir_word(bloques,carpeta,datos['id'])
    datos['artefactos']=verificar_word(bloques,datos['figuras'],carpeta)
    # Utilidad de limpieza ya existente: recibe solo el registro de PNG propios.
    limpieza=dict(artefactos=datos['artefactos'],casos=[dict(modelos=datos['figuras'])])
    previo.limpiar_imagenes(limpieza,carpeta)
    print(f"FINAL: solves={bateria.solves}; matriz={len(datos['matriz'])}; "
          f"figuras={len(datos['figuras'])}; incidencias={len(datos['incidencias'])}; "
          f"frontera={datos['busqueda']}; informe={carpeta/'informe.docx'}",flush=True)
    if datos['ranking']:
        print('Mejor observada: '+str({k:v for k,v in datos['ranking'][0].items() if k!='filas'}),flush=True)
    print(datos['conclusion_validacion'],flush=True)
    return datos,carpeta


def argumentos(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--trayectorias',nargs='+',choices=list(TRAYECTORIAS),default=list(TRAYECTORIAS))
    parser.add_argument('--escenarios',nargs='+',choices=[e.id for e in ESCENARIOS],default=[e.id for e in ESCENARIOS])
    parser.add_argument('--autotest',action='store_true',help='Pruebas internas sin resultados persistentes')
    return parser.parse_args(argv)


class TestSeleccion(unittest.TestCase):
    def test_catalogo_filtros_y_reserva(self):
        self.assertEqual(len(TRAYECTORIAS)*len(ESCENARIOS),96)
        self.assertEqual(sum(LIMITES.values()),480)
        self.assertEqual(TRAYECTORIAS['T03'],vector(-1,1,3,5,7))
        self.assertEqual(argumentos(['--trayectorias','T01','T03','--escenarios','01','06']).escenarios,['01','06'])
        self.assertFalse({(e.patron,e.estado) for e in ESCENARIOS}&{(e.patron,e.estado) for e in VALIDACION})

    def test_cero_positivo_suelo_y_k1(self):
        self.assertFalse(evaluar_numeros([-1,0,1,1,1],TRAYECTORIAS['T04'])['elegible'])
        self.assertTrue(evaluar_numeros([-1,.01,.01,.01,.01],TRAYECTORIAS['T06'])['elegible'])
        self.assertFalse(evaluar_numeros([-2,.01,.01,.01,.01],TRAYECTORIAS['T06'])['suelo_ok'])
        self.assertFalse(evaluar_numeros([1,.01,.01,.01,.01],TRAYECTORIAS['T08'])['k1_minimo'])
        with self.assertRaises(AssertionError): centesimas(.014)

    def test_ranking_y_pareto(self):
        def grupo(id,w,p,j):
            return dict(id=id,tf=TRAYECTORIAS['T06'],resumen=dict(elegible=True,w1=w,posterior=p,j_medio=j))
        grupos=[grupo('A',1,1,1),grupo('B',2,.01,2),grupo('C',1,.5,.5)]
        self.assertEqual([g['id'] for g in clasificar(grupos)],['B','A','C'])
        self.assertTrue(grupos[0]['pareto'])
        self.assertFalse(grupos[2]['pareto'])
        filas=[dict(status='OPTIMAL',auditado=True,elegible=False)]
        self.assertFalse(agregado(filas,1)['elegible'])

    def test_biseccion_certificados_y_desconocidos(self):
        r=bisecar(D('-1'),D('1'),lambda x:'FACTIBLE' if x<=D('.23') else 'INFEASIBLE')
        self.assertEqual(r['inferior'],D('.23'))
        self.assertEqual(r['superior'],D('.24'))
        self.assertEqual(r['estado'],'CERTIFICADO')
        r=bisecar(D('-1'),D('1'),lambda x:'NO_CONCLUYENTE')
        self.assertEqual(r['inferior'],D('-1'))
        self.assertEqual(r['estado'],'NO_CONCLUYENTE')
        self.assertEqual(estado_conjunto([dict(status='NOT_SOLVED',auditado=False)]),'NO_CONCLUYENTE')

    def test_fixtures_equivalentes_sin_resolver(self):
        for e,anterior in zip(ESCENARIOS,previo.CATALOGO):
            self.assertEqual(e.movimientos,anterior.movimientos)
            self.assertEqual(e.estado,anterior.estado)
            modelo,entrada,bn=preparar(e)
            self.assertIs(type(modelo),DifferencesSolver)
            self.assertEqual(entrada['trayectoria_acierto'],None)
            for pa,pf,ant in zip(modelo._precios_acierto,modelo._precios_fallo,
                                 [modelo._precio_inicial]+modelo._precios_acierto[:-1]):
                self.assertEqual(pf.bid,2*ant.bid-pa.bid)
                self.assertEqual(pf.ask-pf.bid,SPREAD)
        cotas=cotas_primernodo()
        self.assertLess(min(c[1] for c in cotas),0)
        self.assertEqual(min(c[2] for c in cotas),D('8.8'))

    def test_integracion_cache_y_solo_solver_autorizado(self):
        from lp_model.full_differences_solver import FullDifferencesSolver
        with patch.object(FullDifferencesSolver,'solve',side_effect=AssertionError('Full prohibido')):
            bateria=Bateria()
            r=bateria.resolver(ESCENARIOS[0],TRAYECTORIAS['T00'],'T00','matriz')
            self.assertEqual(r['status'],'OPTIMAL')
            self.assertTrue(r['auditado'],r['errores'])
            self.assertEqual(bateria.solves,1)
            self.assertIs(bateria.resolver(ESCENARIOS[0],TRAYECTORIAS['T00'],'alias','matriz'),r)
            self.assertEqual(bateria.solves,1)
            self.assertIsNone(bateria.vivos[r['id']][0].trayectoria_acierto)
            with self.assertRaises(ValueError):
                observador.resolver_observando(preparar(ESCENARIOS[0])[0],ta=None,tf=None)

    def test_word_integridad_limpieza_y_no_borrar_ajenos(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(dir=RAIZ) as tmp:
            base=Path(tmp)
            carpeta=previo.nueva_carpeta(base)
            ruta=previo.ruta_imagen(carpeta,'prueba')
            Image.new('RGB',(1500,1500),'white').save(ruta)
            r=dict(grafico='prueba',grafico_sha256=hashlib.sha256(ruta.read_bytes()).hexdigest(),grafico_dimensiones=(1500,1500))
            bloques=[('h',1,'Prueba'),('p','Ausencia None; cero 0; entrada ignorada'),
                     ('table',['A'],[['0']]),('h',4,'Comentarios del usuario'),('comment',),('image','prueba','Figura de prueba')]
            escribir_word(bloques,carpeta,'autotest')
            artefactos=verificar_word(bloques,[r],carpeta)
            limpieza=dict(artefactos=artefactos,casos=[dict(modelos=[r])])
            intruso=carpeta/'_imagenes_temporales'/'ajeno.png'
            intruso.write_bytes(b'no borrar')
            with self.assertRaises(RuntimeError): previo.limpiar_imagenes(limpieza,carpeta)
            self.assertTrue(intruso.exists())
            intruso.unlink()
            # Una tabla alterada no debe superar la puerta de verificación.
            doc=Document(carpeta/'informe.docx')
            doc.tables[0].cell(1,0).text='dato alterado'
            doc.save(carpeta/'informe.docx')
            with self.assertRaises(AssertionError): verificar_word(bloques,[r],carpeta)
            (carpeta/'informe.docx').unlink()
            escribir_word(bloques,carpeta,'autotest')
            verificar_word(bloques,[r],carpeta)
            previo.limpiar_imagenes(limpieza,carpeta)
            self.assertEqual({p.name for p in carpeta.iterdir()},{'informe.docx'})


def main(argv=None):
    args=argumentos(argv)
    cargar_dependencias()
    if args.autotest:
        resultado=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestSeleccion))
        return 0 if resultado.wasSuccessful() else 1
    datos,_=ejecutar(args)
    return 1 if datos['incidencias'] else 0


if __name__=='__main__':
    try: sys.exit(main())
    except Exception:
        traceback.print_exc()
        print('Ejecución fallida: se conserva la evidencia temporal disponible; no se borran informes anteriores.',flush=True)
        sys.exit(1)
