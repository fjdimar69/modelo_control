"""SPEC-006C v0.6: batería congelada, pareada y reproducible (sin backtest).

Desde la raíz, PowerShell::

    $env:PYTHONPATH='src'
    ./env311/Scripts/python.exe experiments/001-differences_solver/experimentos_max_equity_trayectoria_fallo.py
    # Selección estable: 06.1 conserva su número aunque se omitan otros casos.
    .../python.exe experiments/001-differences_solver/experimentos_max_equity_trayectoria_fallo.py --experimentos 01 06 --objetivos FINAL
    .../python.exe experiments/001-differences_solver/experimentos_max_equity_trayectoria_fallo.py --autotest

Dependencias existentes: las del proyecto, python-docx, lxml y Pillow.

Contrato para una futura skill: editar únicamente CATALOGO para añadir casos;
usar siempre ambos modelos; no cambiar límites/parámetros del solver; conservar
la numeración y los directorios anteriores. Única salida de resultados:
resultados/max_equity_trayectoria_fallo/<UTC_UUID>/informe.docx, autosuficiente.
Las entradas, resultados, errores y trazabilidad se mantienen en memoria y
se incorporan al Word; no se escriben Markdown, JSON ni logs de resultados.
PNG propios en _imagenes_temporales/: solo se borran tras verificar el DOCX.
Si falla el dibujo, la creación/validación del Word o su limpieza, se conserva
el diagnóstico disponible y se informa su ubicación por consola, con salida 1.
No se eliminan archivos ajenos ni informes de otras ejecuciones.
Los comentarios del usuario quedan vacíos. Cada ejecución crea archivos nuevos.
Exit codes: 0=validado (incluye infactibilidad esperada), 1=fallo de ejecución,
validación o informe, 2=argumentos/dependencias inválidos antes de empezar.
--autotest usa solo directorios temporales; no genera resultados persistentes.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, is_dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
from zipfile import ZipFile


RAIZ = Path(__file__).resolve().parents[2]
BASE_SALIDA = Path(__file__).resolve().parent / 'resultados' / 'max_equity_trayectoria_fallo'
MODOS = ('FINAL', 'SUMA', 'SUMA_PONDERADA')
TOL = 1e-6
LOT_TOL = 1e-8
SPREAD = D('0.00012')
PASO_PRECIO = D('0.00100')
PUNTO = D('0.00001')
PASO_LOTES = D('0.01')
MAX_LOTES = D('0.10')
ESTRATEGIA = 'EstrategiaMaximizarEquityConTrayectoriaFallo'
UNIDADES = 'lotes × puntos (punto = 0.00001); no moneda de cuenta'


@dataclass(frozen=True)
class Experimento:
    numero: int
    titulo: str
    descripcion: str
    objetivo: str
    movimientos: tuple[int, ...]
    estado: str = 'S0'
    piso: str = '-12.00'
    esperado: str = 'OPTIMAL'
    optimo_n1: str | None = None
    cota_fallo: str | None = None
    # None expresa ausencia. Una tupla, incluidos ceros, es una entrada explícita.
    trayectoria_acierto: tuple[str | None, ...] | None = None

    @property
    def id(self):
        return f'EXP-{self.numero:02d}'


# Los movimientos describen el camino predicho de acierto, no datos observados.
# 09–12 son problemas pequeños calculables mediante enumeración independiente.
MIXTO = (1, 1, -1, 1, -1)
CATALOGO = (
    Experimento(1, 'Tendencia alcista', 'Cinco subidas consecutivas sin posiciones previas.',
                'Estudiar aperturas/cierres y comprobar el piso en cada fallo.', (1, 1, 1, 1, 1)),
    Experimento(2, 'Tendencia bajista', 'Cinco bajadas consecutivas sin posiciones previas.',
                'Contrastar la respuesta vendedora y la equivalencia de formulaciones.', (-1, -1, -1, -1, -1)),
    Experimento(3, 'Alternancia con inicio alcista', 'Cambios de dirección desde una subida.',
                'Auditar decisiones no anticipativas y pisos bajo alternancia.', (1, -1, 1, -1, 1)),
    Experimento(4, 'Alternancia con inicio bajista', 'Patrón inverso del experimento 03.',
                'Comprobar contabilidad y equivalencia al invertir las direcciones.', (-1, 1, -1, 1, -1)),
    Experimento(5, 'Camino mixto de referencia', 'Dos subidas y después alternancia, sin previas.',
                'Servir de referencia para separar el efecto de los estados iniciales.', MIXTO),
    Experimento(6, 'Camino mixto con compra previa', 'Mismo camino 05; BUY residual de 0.02 lotes.',
                'Medir el efecto de conservar o cerrar una compra anterior.', MIXTO, 'SB'),
    Experimento(7, 'Camino mixto con venta previa', 'Mismo camino 05; SELL residual de 0.03 lotes.',
                'Medir el efecto de conservar o cerrar una venta anterior.', MIXTO, 'SS'),
    Experimento(8, 'Camino mixto con historial', 'BUY y SELL residuales y un cierre parcial ya realizado.',
                'Verificar BN histórico 0.30 sin volver a cargar el cierre anterior.', MIXTO, 'SH'),
    Experimento(9, 'Piso activo sin previas', 'Una subida; piso de fallo -5.60.',
                'Contrastar óptimo exacto 4.40 y BUY raíz 0.05 con piso activo.', (1,), piso='-5.60', optimo_n1='4.40'),
    Experimento(10, 'Piso activo con historial', 'Una subida con historial SH; piso -5.16.',
                'Contrastar óptimo 8.84, BUY 0.05 y cierre raíz de SELL previa.', (1,), 'SH', '-5.16', optimo_n1='8.84'),
    Experimento(11, 'Piso imposible sin previas', 'Una subida; piso 9.00 superior al máximo EQf 8.80.',
                'Exigir INFEASIBLE en los dos modelos y evitar gráficos inventados.', (1,), piso='9.00', esperado='INFEASIBLE', cota_fallo='8.80'),
    Experimento(12, 'Piso imposible con historial', 'Una subida con SH; piso 15.00 > máximo EQf 14.24.',
                'Detectar imposibilidad conservando explícitamente el estado previo.', (1,), 'SH', '15.00', 'INFEASIBLE', cota_fallo='14.24'),
)


def cargar_dependencias():
    """Carga perezosa: --help no depende de matplotlib, SCIP ni Word."""
    global plt, Document, Inches, Mm, Pt, pywraplp, Price, PredictorBase
    global CalculadorTrayectoriaBase, ControladorMPC, AdaptadorLP
    global DifferencesSolver, FullDifferencesSolver, ObjetivoEquity, Estrategia, ForexDrawing
    global pruebas, observador
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from docx import Document
    from docx.shared import Inches, Mm, Pt
    from ortools.linear_solver import pywraplp
    from common.price import Price
    from predict_ia.predictor_base import PredictorBase
    from mcpa.trayectoria_base import CalculadorTrayectoriaBase
    from mcpa.controlador import ControladorMPC
    from mcpa.adaptador_lp import AdaptadorLP
    from lp_model.differences_solver import DifferencesSolver
    from lp_model.full_differences_solver import FullDifferencesSolver
    from lp_model.differences_solver_estrategias import (
        ObjetivoEquity, EstrategiaMaximizarEquityConTrayectoriaFallo as Estrategia)
    from drawing.forex_drawing import ForexDrawing

    # Reutilizamos los auditores existentes sin añadir tests/ a sys.path.
    # No se copian las ecuaciones de contabilidad ni la formulación MILP.
    for nombre in ('auditoria_soluciones', 'test_equivalencia_modelos',
                   'test_estrategia_maximizar_equity_con_trayectoria_fallo'):
        ruta = RAIZ / 'tests' / 'differences_solver' / f'{nombre}.py'
        spec = importlib.util.spec_from_file_location(nombre, ruta)
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nombre] = modulo
        spec.loader.exec_module(modulo)
    observador = sys.modules['test_equivalencia_modelos']
    pruebas = sys.modules['test_estrategia_maximizar_equity_con_trayectoria_fallo']
    if pywraplp.Solver.CreateSolver('SCIP') is None:
        raise RuntimeError('SCIP no está disponible en este OR-Tools')


def serializar(valor):
    """Decimal se conserva como texto exacto; las claves de nodo son explícitas."""
    if isinstance(valor, D):
        return str(valor)
    if isinstance(valor, Price):
        return dict(bid=str(valor.bid), ask=str(valor.ask))
    if isinstance(valor, datetime):
        return valor.isoformat()
    if is_dataclass(valor):
        return serializar(asdict(valor))
    if isinstance(valor, dict):
        return {str(k): serializar(v) for k, v in valor.items()}
    if isinstance(valor, (tuple, list)):
        return [serializar(v) for v in valor]
    return valor


def cotizacion(bid):
    bid = D(str(bid))
    return Price(bid=bid, ask=bid + SPREAD)


def preparar(exp, modo, clase):
    """Reproduce la preparación real hasta solve, sin aplicar decisiones raíz.

    BackTest.ejecutar delega en ControladorMPC.ejecutar. Aquí no se llama a
    ejecutar: esa llamada operaría el Market y dibujaría datos de depuración.
    Se usan Market, simetría y AdaptadorLP reales sobre instancias nuevas.
    """
    n = len(exp.movimientos)

    class PredictorFijo(PredictorBase):
        def predecir(self, historial, precio_actual, n_horizonte):
            assert n_horizonte == n
            bid, camino = precio_actual.bid, []
            for movimiento in exp.movimientos:
                bid += PASO_PRECIO * movimiento
                camino.append(cotizacion(bid))
            return camino

    class TrayectoriaFija(CalculadorTrayectoriaBase):
        def __init__(self, valores):
            self.valores = valores

        def calcular(self, eq_real, instante, n_horizonte, **kwargs):
            if self.valores is None:
                return None
            assert len(self.valores) == n_horizonte
            return [None if v is None else float(v) for v in self.valores]

    predictor = PredictorFijo()
    calc_a = TrayectoriaFija(exp.trayectoria_acierto)
    calc_f = TrayectoriaFija([D(exp.piso)] * n)
    estrategia = Estrategia(ObjetivoEquity[modo])
    controlador = ControladorMPC(predictor, calc_a, calc_f, n, SPREAD,
                                estrategia, pip_size=PUNTO, lots_max=float(MAX_LOTES))
    market = controlador.market
    historial = []
    t = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    if exp.estado in ('SB', 'SH'):
        lotes = D('.03') if exp.estado == 'SH' else D('.02')
        buy = market.open_buy(cotizacion('1.24938'), lotes, t)
        historial.append(dict(evento='abrir BUY', ticket=buy.ticket, lotes=lotes,
                              precio=cotizacion('1.24938'), fecha=t))
    if exp.estado in ('SS', 'SH'):
        ts = t.replace(minute=1)
        sell = market.open_sell(cotizacion('1.25050'), D('.03'), ts)
        historial.append(dict(evento='abrir SELL', ticket=sell.ticket, lotes=D('.03'),
                              precio=cotizacion('1.25050'), fecha=ts))
    if exp.estado == 'SH':
        tc = t.replace(minute=2)
        market.close_position(buy.ticket, cotizacion('1.24980'), tc, D('.01'))
        historial.append(dict(evento='cerrar BUY parcial', ticket=buy.ticket,
                              lotes=D('.01'), precio=cotizacion('1.24980'), fecha=tc))
    p0 = cotizacion('1.25000')
    mag = market.magnitudes(p0)
    aciertos = predictor.predecir([], p0, n)
    fallos = controlador._calcular_fallo(p0, aciertos)
    argumentos = dict(precios_acierto=aciertos, precios_fallo=fallos,
                      precio_actual=p0, open_trades=market.positions_open)
    ta = calc_a.calcular(mag.eq, 0, n, **argumentos)
    tf = calc_f.calcular(mag.eq, 0, n, **argumentos)
    previas = [p for _, p in AdaptadorLP.traducir(market.positions_open)]
    modelo = clase(spread=SPREAD, estrategia=estrategia, pip_size=PUNTO,
                   lots_max=float(MAX_LOTES), solver_name='SCIP')
    modelo.set_precio_inicial(p0)
    modelo.set_precios(aciertos, fallos)
    modelo.add_posiciones_pasadas(previas)
    entrada = dict(estado=exp.estado, n=n, t0=t.replace(minute=3),
                   precio_inicial=p0, precios_acierto=aciertos, precios_fallo=fallos,
                   trayectoria_acierto=exp.trayectoria_acierto,
                   trayectoria_fallo=[D(exp.piso)] * n,
                   historial=historial, bn_historico=market.bn_acumulado,
                   eq_antes_operar=market.eq_real(p0),
                   posiciones_previas=[dict(ticket=p.ticket, tipo=type(p).__name__,
                                             apertura=p.open, lotes=D(str(p.lots_max))) for p in previas])
    # Estas comprobaciones detectan errores en los fixtures antes de optimizar.
    assert market.eq_real(p0) == D(dict(S0='0', SB='1.00', SS='1.14', SH='2.44')[exp.estado])
    assert market.bn_acumulado == (D('.30') if exp.estado == 'SH' else 0)
    for pa, pf, anterior in zip(aciertos, fallos, [p0] + aciertos[:-1]):
        assert pa.ask - pa.bid == pf.ask - pf.bid == SPREAD
        assert pf.bid == 2 * anterior.bid - pa.bid
    return modelo, serializar(entrada), ta, tf, float(market.bn_acumulado)


def expectativas(exp, modelo, bn, modo):
    if len(exp.movimientos) == 1:
        valor, calendarios = pruebas.oraculo_n1(modelo._posiciones_pasadas, bn, float(exp.piso))
        if exp.esperado == 'INFEASIBLE':
            assert valor is None
            assert D(exp.cota_fallo) < D(exp.piso)
            return dict(metodo='Enumeración Decimal independiente N=1',
                        objetivo=None, calendarios=[], maximo_eqf=exp.cota_fallo)
        assert valor == D(exp.optimo_n1)
        assert calendarios == ({(5, 0, 0, 3)} if exp.estado == 'SH' else {(5, 0)})
        return dict(metodo='Enumeración Decimal independiente N=1', objetivo=str(valor),
                    calendarios=sorted(calendarios), piso_activo=exp.piso)
    # Testigo constructivo N=5: cerrar previas en raíz y no abrir nada.
    # Su equity constante demuestra factibilidad; no se inventa el óptimo.
    e = D(dict(S0='0', SB='1.00', SS='1.14', SH='2.44')[exp.estado])
    assert e >= D(exp.piso)
    factor = {'FINAL': 1, 'SUMA': 5, 'SUMA_PONDERADA': 15}[modo]
    return dict(metodo='Testigo: cerrar todas las previas en raíz y no abrir nuevas',
                equity_constante=str(e), cota_inferior_objetivo=str(e * factor),
                optimo='No prefijado; se exige OPTIMAL, cota coincidente y auditoría por eventos')


def decisiones_comunes(ctx):
    d = {'C0': ctx.C0.var.solution_value(), 'V0': ctx.V0.var.solution_value()}
    for nombre in ('C', 'V', 'cC', 'cV'):
        for clave, posicion in getattr(ctx, nombre).items():
            d[f'{nombre}:{clave!r}'] = posicion.var.solution_value()
    return d


def resolver_modelo(exp, modo, clase):
    """Registra errores reales y conserva DTO/valores incluso si falla la auditoría."""
    inicio = time.perf_counter()
    dato = dict(modelo=clase.__name__, status='ERROR', validado=False, errores=[],
                grafico=None, parametros_scip=[])
    vivo = None
    try:
        modelo, entrada, ta, tf, bn = preparar(exp, modo, clase)
        dato['entrada'] = entrada
        dato['expectativa'] = expectativas(exp, modelo, bn, modo)
        original = pywraplp.Solver.SetSolverSpecificParametersAsString

        def capturar(lp, parametros):
            ok = original(lp, parametros)
            dato['parametros_scip'].append(dict(texto=parametros, aceptado=ok))
            return ok

        with patch.object(pywraplp.Solver, 'SetSolverSpecificParametersAsString', capturar):
            registro = observador.resolver_observando(modelo, bn, ta=ta, tf=tf)
        dato['uso_trayectorias'] = dict(modelo._estrategia.uso_trayectorias)
        ctx = registro['ctx']
        status = registro['status']
        nombres = {getattr(pywraplp.Solver, s): s for s in
                   ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNBOUNDED', 'ABNORMAL', 'NOT_SOLVED')}
        dato.update(status=nombres.get(status, f'DESCONOCIDO:{status}'),
                    status_codigo=status, backend=ctx.lp.SolverVersion(),
                    variables=ctx.lp.NumVariables(), restricciones=ctx.lp.NumConstraints(),
                    tiempo_solver_ms=ctx.lp.WallTime())
        if registro['par'] is not None:
            problema, solucion = registro['par']
            dato.update(objetivo=ctx.lp.Objective().Value(), cota=ctx.lp.Objective().BestBound(),
                        resultado_dto=serializar(solucion), decisiones=decisiones_comunes(ctx))
            nodos = []
            for k, s in [(0, None)] + [(k, s) for k in range(1, ctx.N + 1) for s in ('a', 'f')]:
                key = 0 if k == 0 else (k, s)
                fila = dict(k=k, escenario=s, pl=ctx.PL[key].solution_value(),
                            bn=ctx.BN[key].solution_value(), eq=ctx.EQ[key].solution_value())
                fila['eqc'] = (getattr(ctx, 'EQC', {}).get(key).solution_value()
                               if key in getattr(ctx, 'EQC', {}) else None)
                fila['piso'] = tf[k - 1] if s == 'f' else None
                fila['margen'] = fila['eq'] - fila['piso'] if s == 'f' else None
                nodos.append(fila)
            dato['nodos'] = nodos
            # El DTO público redondea a 2 decimales. Para el cumplimiento visual
            # pasamos una copia con valores crudos, conservando el DTO original.
            magnitudes = {(r['k'], r['escenario']): replace(
                solucion.magnitudes[r['k'], r['escenario']], pl=r['pl'], bn=r['bn'],
                eq=r['eq'], eq_close=r['eqc']) for r in nodos if r['k'] > 0}
            cruda = replace(solucion, pl0=nodos[0]['pl'], bn0=nodos[0]['bn'],
                            eq0=nodos[0]['eq'], magnitudes=magnitudes)
            vivo = (problema, cruda)
        if exp.esperado == 'INFEASIBLE':
            assert status == pywraplp.Solver.INFEASIBLE, f'Se esperaba INFEASIBLE; recibido {dato["status"]}'
            assert registro['par'] is None
        else:
            # Reutiliza restricciones, lotes, DTO, contabilidad independiente,
            # pisos de fallo, objetivo crudo, EQC y certificado de optimalidad.
            pruebas.TestEstrategiaEquity().comprobar(modelo, registro, bn, ObjetivoEquity[modo], tf)
            assert status == pywraplp.Solver.OPTIMAL
            esperado = dato['expectativa']
            if 'calendarios' in esperado:
                calendario = [round(ctx.C0.var.solution_value() * 100),
                              round(ctx.V0.var.solution_value() * 100)]
                for j, p in enumerate(modelo._posiciones_pasadas):
                    cierres = ctx.cC if type(p).__name__ == 'CompraPasada' else ctx.cV
                    calendario.append(round(cierres['past', j, 0].var.solution_value() * 100))
                assert tuple(calendario) in esperado['calendarios']
                assert abs(dato['objetivo'] - float(esperado['objetivo'])) <= TOL
                assert abs(ctx.EQ[1, 'f'].solution_value() - float(exp.piso)) <= TOL
            else:
                assert dato['objetivo'] >= float(esperado['cota_inferior_objetivo']) - TOL
        dato['validado'] = True
    except Exception as exc:
        dato['errores'].append(dict(tipo=type(exc).__name__, mensaje=str(exc), traza=traceback.format_exc()))
    dato['segundos'] = time.perf_counter() - inicio
    return dato, vivo


def comparar(resultados, exp):
    a, b = resultados
    if not all(r['validado'] for r in resultados):
        return 'fail', 'Algún modelo no supera la resolución/auditoría; consultar errores.'
    if a['entrada'] != b['entrada']:
        return 'fail', 'Entradas distintas: comparación inválida.'
    if exp.esperado == 'INFEASIBLE':
        return 'infactibilidad esperada', 'Ambos INFEASIBLE; oráculo independiente sin calendario factible.'
    if abs(a['objetivo'] - b['objetivo']) > TOL:
        return 'fail', 'Los óptimos certificados difieren por encima de la tolerancia.'
    da, db = a['decisiones'], b['decisiones']
    if da.keys() != db.keys():
        return 'fail', 'No coinciden las variables de decisión comunes.'
    diferencia = max((abs(da[k] - db[k]) for k in da), default=0)
    if diferencia > LOT_TOL:
        return 'óptimo alternativo', (
            f'Máxima diferencia de lotes {diferencia:.8g}. Cada plan satisface por separado '
            'la contabilidad por eventos, restricciones comunes y pisos; ambos tienen óptimo '
            'y cota coincidentes. Full añade EQC definido, sin coeficiente en objetivo. '
            'La proyección común admite ambos calendarios (SPEC-006A/B).')
    return 'pass', 'Mismo óptimo certificado y mismas decisiones comunes dentro de tolerancia.'


def dibujar_pareja(caso, vivos, carpeta):
    figuras = []
    anteriores = set(plt.get_fignums())
    try:
        for resultado, vivo in zip(caso['modelos'], vivos):
            if vivo is None:
                continue
            try:
                titulo = f'{caso["id"]} {caso["modo"]} — {resultado["modelo"]}\n{ESTRATEGIA}'
                figura = ForexDrawing().draw(*vivo, titulo=titulo, mostrar=False,
                                            tolerancia_equity=TOL)
                figuras.append((resultado, figura))
            except Exception as exc:
                caso['errores'].append(f'Dibujo {resultado["modelo"]}: {type(exc).__name__}: {exc}')
                caso['veredicto'] = 'fail'
        # Mismas escalas de precios/equity en los dos gráficos comparativos.
        for indice in (0, 2):
            if figuras:
                limites = [f.axes[indice].get_ylim() for _, f in figuras]
                for _, f in figuras:
                    f.axes[indice].set_ylim(min(v[0] for v in limites), max(v[1] for v in limites))
        for resultado, figura in figuras:
            try:
                identificador = f'{caso["experimento"]}_{caso["id"]}_{caso["modo"]}_{resultado["modelo"]}'
                ruta = ruta_imagen(carpeta, identificador)
                figura.savefig(ruta, dpi=150)
                from PIL import Image
                with Image.open(ruta) as imagen:
                    dimensiones = imagen.size
                    imagen.verify()
                if min(dimensiones) < 1500:
                    raise ValueError(f'PNG insuficiente: {dimensiones}')
                resultado.update(grafico=identificador,
                                 grafico_sha256=hashlib.sha256(ruta.read_bytes()).hexdigest(),
                                 grafico_dimensiones=dimensiones)
            except Exception as exc:
                caso['errores'].append(f'Guardar PNG {resultado["modelo"]}: {type(exc).__name__}: {exc}')
                caso['veredicto'] = 'fail'
    except Exception as exc:
        caso['errores'].append(f'Dibujo: {type(exc).__name__}: {exc}')
        caso['veredicto'] = 'fail'
    finally:
        # También cierra una figura si el renderer lanza antes de devolverla.
        for numero in set(plt.get_fignums()) - anteriores:
            plt.close(numero)


def git(*argumentos):
    p = subprocess.run(['git', '-c', f'safe.directory={RAIZ.as_posix()}', *argumentos],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode:
        raise RuntimeError(p.stderr.strip())
    return p.stdout.strip()


def metadatos():
    raiz_git = Path(git('rev-parse', '--show-toplevel')).resolve()
    if raiz_git != RAIZ:
        raise RuntimeError(f'Raíz Git inesperada: {raiz_git}')
    rutas = [Path(__file__).resolve(), RAIZ / 'AGENTS.md']
    for base in ('src/lp_model', 'src/drawing', 'src/mcpa', 'src/market', 'src/common',
                 'src/predict_ia', 'tests/differences_solver', 'docs', 'specs/006-differences-strategies'):
        rutas.extend(p for p in (RAIZ / base).rglob('*')
                     if p.is_file() and p.suffix in ('.py', '.md'))
    hashes = {p.relative_to(RAIZ).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(set(rutas))}
    fuentes = ['src/lp_model', 'src/drawing/forex_drawing.py',
               'experiments/001-differences_solver/experimentos_max_equity_trayectoria_fallo.py',
               'tests/differences_solver', 'specs/006-differences-strategies']
    no_versionados = git('ls-files', '--others', '--exclude-standard', '--', *fuentes).splitlines()
    return dict(spec='SPEC-006C v0.6', commit=git('rev-parse', 'HEAD'),
                git_status=git('status', '--short'), diff_relevante=git('diff', '--', *fuentes),
                fuentes_no_versionadas={p: (RAIZ / p).read_text(encoding='utf-8')
                                         for p in no_versionados if Path(p).suffix in ('.py', '.md')},
                sha256=hashes, python=sys.version, interprete=sys.executable,
                versiones={n: importlib.metadata.version(n) for n in ('ortools', 'matplotlib', 'python-docx', 'lxml', 'Pillow')},
                plataforma=platform.platform(), backend=pywraplp.Solver.CreateSolver('SCIP').SolverVersion(),
                comando=subprocess.list2cmdline([sys.executable, *sys.argv]),
                reproducir='Desde raíz, PowerShell: $env:PYTHONPATH="src"; ' +
                          subprocess.list2cmdline([str(Path('env311/Scripts/python.exe')), *sys.argv]),
                datos='SINTETICO-006C-v0.6-20260105; mismos datos económicos; Ta ausente en lugar de relleno cero',
                semilla=None, aleatoriedad='Sin muestreo; no se cambia la semilla del backend',
                configuracion=serializar(dict(spread=SPREAD, incremento=PASO_PRECIO, punto=PUNTO,
                                              paso_lotes=PASO_LOTES, max_lotes=MAX_LOTES,
                                              tolerancia_equity=TOL, tolerancia_lotes=LOT_TOL)),
                preparacion='BackTest delega en ControladorMPC; se reutilizan Market, simetría y AdaptadorLP. '
                            'No se llama a ejecutar ni se aplican decisiones a los Markets de entrada.',
                limites='Sin backtest, rendimiento de trading, inferencia estadística ni garantía de estabilidad. '
                        'BN es incremento local por nodo; EQ acumula BN histórico y de su ruta. '
                        'EQC excluye aperturas propias del nodo y no entra en el objetivo.')


def nueva_carpeta(base):
    # mkdir exclusivo impide sobrescribir un run y sus anotaciones manuales.
    base.mkdir(parents=True, exist_ok=True)
    carpeta = base / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ_') + uuid4().hex[:8])
    carpeta.mkdir(exist_ok=False)
    (carpeta / '_imagenes_temporales').mkdir()
    return carpeta


def ruta_imagen(carpeta, identificador):
    """Ruta propia; el informe identifica figuras, no enlaza PNG que se borrarán."""
    if not identificador or Path(identificador).name != identificador or '/' in identificador or '\\' in identificador:
        raise ValueError('Identificador de figura inválido')
    return carpeta / '_imagenes_temporales' / (identificador + '.png')


def numero(valor):
    # repr conserva ida/vuelta de float; Decimal ya se conserva como texto exacto.
    return '-' if valor is None else (repr(valor) if isinstance(valor, float) else str(valor))


def trayectoria_en(valor, k, uso):
    dato = None if valor is None else valor[k - 1]
    if dato is None:
        return '- (sin trayectoria)'
    texto = f'{float(dato):.2f}'
    return texto + (' (ignorada)' if uso == 'ignorada' else f' ({uso})')


def detalle_exacto(valor, prefijo=''):
    """Filas nativas completas: ruta, tipo y valor, sin ambigüedad None/texto."""
    if isinstance(valor, dict) and valor:
        for clave, dato in valor.items():
            yield from detalle_exacto(dato, f'{prefijo}.{clave}' if prefijo else str(clave))
    elif isinstance(valor, (tuple, list)) and valor:
        for i, dato in enumerate(valor):
            yield from detalle_exacto(dato, f'{prefijo}[{i}]')
    else:
        yield [prefijo, 'ausente' if valor is None else type(valor).__name__, numero(valor)]


def registro_figuras(datos):
    return [[c['id'], c['modo'], r['modelo'], r.get('resultado_dto') is not None,
             r.get('grafico') or '-', 'generada' if r.get('grafico') else
             ('error de dibujo' if r.get('resultado_dto') is not None else 'sin solución')]
            for c in datos['casos'] for r in c['modelos']]


def bloques_informe(datos):
    """Contenido editable del único Word; nunca resuelve otra vez."""
    b = []
    def h(n, texto): b.append(('h', n, texto))
    def p(texto): b.append(('p', str(texto)))
    def tabla(columnas, filas): b.append(('table', columnas, [[numero(x) for x in f] for f in filas]))
    def comentario(titulo='Comentarios del usuario'):
        h(4, titulo)
        b.append(('comment',))
    h(1, 'Experimentos de maximización de equity con trayectoria de fallo')
    p(f'SPEC-006C v0.6 · Ejecución {datos["id"]} · {datos["inicio_utc"]}')
    p('Objetivo: comparar DifferencesSolver y FullDifferencesSolver sobre entradas idénticas e independientes. '
      'Alcance: optimización congelada con datos sintéticos, sin aplicación de decisiones al mercado.')
    p(f'Estrategia: {ESTRATEGIA}. FINAL=EQ(N,a); SUMA=Σ EQ(k,a); '
      'SUMA_PONDERADA=Σ (N−k+1) EQ(k,a), k=1…N. En todos los modos EQ(k,f) ≥ Tf[k−1]. '
      'Ta no se usa. No se añaden condiciones de crecimiento. Unidades: ' + UNIDADES + '.')
    p('Configuración común: ' + json.dumps(datos['metadatos']['configuracion'], ensure_ascii=False))
    p('Equivalencia: entradas iguales, status OPTIMAL, cota=objetivo, auditoría por eventos y óptimo común '
      'con tolerancia absoluta 1e−6; lotes 1e−8. No se exige igualdad de calendarios alternativos. '
      'Para INFEASIBLE se exige el oráculo independiente; FEASIBLE no equivale a OPTIMAL.')
    h(2, 'Índice y estado de los experimentos')
    casos = {c['id']: c for c in datos['casos']}
    tabla(['Nº', 'Título', 'Descripción', *MODOS], [
        [f'{e.numero:02d}', e.titulo, e.descripcion,
         *[casos.get(f'{e.numero:02d}.{i}', {}).get('veredicto', 'no ejecutado') for i in range(1, 4)]] for e in CATALOGO])
    for exp in CATALOGO:
        seleccionados = [casos[f'{exp.numero:02d}.{i}'] for i in range(1, 4) if f'{exp.numero:02d}.{i}' in casos]
        if not seleccionados:
            continue
        b.append(('break',))
        h(2, f'Experimento {exp.numero:02d} — {exp.titulo}')
        p('Descripción: ' + exp.descripcion)
        p('Objetivo del experimento: ' + exp.objetivo)
        entrada = next((r.get('entrada') for c in seleccionados for r in c['modelos'] if r.get('entrada')), None)
        if entrada:
            p(f'Estado {entrada["estado"]}; t0={entrada["t0"]}; BN histórico={entrada["bn_historico"]}; '
              f'EQ antes de operar={entrada["eq_antes_operar"]}; horizonte={entrada["n"]}.')
            precios = [[0, entrada['precio_inicial']['bid'], entrada['precio_inicial']['ask'], '—', '—', '—', '—']]
            uso = next((r.get('uso_trayectorias', {}) for c in seleccionados
                        for r in c['modelos'] if r.get('uso_trayectorias')), {})
            for k, (pa, pf) in enumerate(zip(entrada['precios_acierto'], entrada['precios_fallo']), 1):
                precios.append([k, pa['bid'], pa['ask'], pf['bid'], pf['ask'],
                    trayectoria_en(entrada['trayectoria_acierto'], k, uso.get('a', 'desconocido')),
                    trayectoria_en(entrada['trayectoria_fallo'], k, uso.get('f', 'desconocido'))])
            tabla(['k', 'Bid a', 'Ask a', 'Bid f', 'Ask f', 'Ta / uso', 'Tf / uso'], precios)
            tabla(['Ticket', 'Tipo', 'Precio apertura', 'Lotes pendientes'],
                  [[r['ticket'], r['tipo'], r['apertura'], r['lotes']] for r in entrada['posiciones_previas']])
            if not entrada['posiciones_previas']: p('Sin posiciones anteriores.')
            for evento in entrada['historial']:
                p('Historial sintético: ' + json.dumps(evento, ensure_ascii=False))
        p('Esperado: ' + exp.esperado + '. ' + ('Óptimo exacto ' + exp.optimo_n1 if exp.optimo_n1 else
          'Máximo EQf ' + exp.cota_fallo if exp.cota_fallo else 'Factible por testigo; óptimo no prefijado.'))
        for i, modo in enumerate(MODOS, 1):
            id_caso = f'{exp.numero:02d}.{i}'
            if id_caso not in casos:
                h(3, f'{id_caso} {modo}')
                p('No ejecutado: omitido por selección CLI.')
                comentario()
                continue
            caso = casos[id_caso]
            h(3, f'{id_caso} {modo}')
            p(f'Veredicto automático: {caso["veredicto"]}. {caso["comparacion"]}')
            for error in caso['errores']: p('Error: ' + error)
            tabla(['Modelo', 'Status', 'Objetivo crudo', 'Cota', 'Auditado', 'Segundos'],
                  [[r['modelo'], r['status'], r.get('objetivo'), r.get('cota'), r['validado'], r['segundos']]
                   for r in caso['modelos']])
            for r in caso['modelos']:
                h(4, r['modelo'])
                p('Oráculo/expectativa: ' + json.dumps(r.get('expectativa', {}), ensure_ascii=False))
                for err in r['errores']:
                    p(f'Error {err["tipo"]}: {err["mensaje"]}. Traza completa:')
                    b.append(('code', err['traza']))
                if r.get('nodos'):
                    tabla(['Nodo', 'PL crudo', 'BN local crudo', 'EQ crudo', 'EQC (Full)', 'Tf', 'EQf−Tf'],
                          [[str(f['k']) + (f['escenario'] or ''), f['pl'], f['bn'], f['eq'], f['eqc'], f['piso'], f['margen']]
                           for f in r['nodos']])
                    operaciones = []
                    for j, pos in enumerate(r['resultado_dto']['posiciones'], 1):
                        if pos['lotes_apertura'] <= LOT_TOL: continue
                        operaciones.append([j, pos['tipo'], str(pos['instante_apertura']) + (pos['escenario_apertura'] or ''),
                                            pos['precio_apertura'], pos['lotes_apertura'], 'apertura/previa'])
                        for cierre in pos['cierres']:
                            operaciones.append([j, pos['tipo'], str(cierre['instante']) + (cierre['escenario'] or ''),
                                                cierre['precio_cierre'], cierre['lotes'], 'cierre'])
                    tabla(['Posición', 'Lado', 'k/escenario (−1=previa)', 'Precio', 'Lotes', 'Evento'], operaciones)
                    p('Los cierres en ramas alternativas son contingentes; no se suman entre rutas. '
                      'Valores crudos para validar; etiquetas gráficas/DTO se muestran a dos decimales.')
                p('Registro numérico completo: rutas de campos, tipos y valores exactos. '
                  'Los campos ausentes se indican con guion y tipo ausente; no equivalen a cero.')
                tabla(['Campo', 'Tipo', 'Valor exacto'], list(detalle_exacto(r)))
                if r['grafico']:
                    b.append(('image', r['grafico'], f'Figura {id_caso} — {modo} — {r["modelo"]}'))
                else:
                    p('Sin gráfico: no hay solución disponible.' if not r.get('resultado_dto') else
                      'Fallo de gráfico: existe solución; consultar errores del caso.')
            comentario()
        comentario()
    h(2, 'Cobertura, fallos y conclusiones técnicas')
    total = len(CATALOGO) * len(MODOS)
    p(f'Casos pareados ejecutados: {len(datos["casos"])} de {total}; '
      f'invocaciones intentadas: {sum(len(c["modelos"]) for c in datos["casos"])} de {total * 2}. '
      f'Estado de la batería: {datos["estado"]}. Resolución y gráficos: {datos.get("segundos", 0):.2f} s.')
    figuras = registro_figuras(datos)
    p(f'Gráficos esperados por soluciones disponibles: {sum(f[3] for f in figuras)}; '
      f'gráficos generados para incrustar: {sum(f[5] == "generada" for f in figuras)}.')
    tabla(['Caso', 'Modo', 'Modelo', 'Solución disponible', 'Identificador figura', 'Estado'], figuras)
    tabla(['Requisito', 'Evidencia'], [
        ['EXP-01', 'Catálogo, configuración e historial Decimal completos en este Word.'],
        ['EXP-02', 'Dos preparaciones independientes y comparación exacta de entradas por subcaso.'],
        ['EXP-03', 'Auditor existente, pisos, objetivo/cota, oráculo N=1 y clasificación de alternativas.'],
        ['EXP-04 / EXP-05', 'PNG de ForexDrawing por solución; Tf frente a EQf crudo, mismas escalas. EQC en tablas.'],
        ['EXP-06', 'Única salida informe.docx; datos completos, PNG incrustados y notas nativas vacías.'],
        ['EXP-07', 'Commit, diff relevante, fuentes no versionadas, hashes y versiones en anexos de este Word.'],
        ['EXP-08', 'Carpeta exclusiva; errores por modelo/caso; continuación y exit code global.'],
        ['EXP-09', '--autotest temporal y suite de regresión existente; evidencias de revisión separadas.'],
        ['EXP-10', 'Un único script, filtros estables, funciones internas y contrato en docstring/--help.'],
        ['EXP-11', 'PNG propios temporales: solo se eliminan después de verificar el Word. Fallos conservan diagnóstico.']])
    p('Los requisitos se consideran satisfechos solo para casos ejecutados sin fallos. '
      'Las pruebas automatizadas y la revisión visual se registran en la entrega; esta tabla identifica las evidencias del runner.')
    p(datos['metadatos']['limites'])
    h(2, 'Trazabilidad y reproducción')
    m = datos['metadatos']
    p(f'Commit {m["commit"]}; Python {m["python"]}; backend {m["backend"]}.')
    p('Versiones: ' + json.dumps(m['versiones'], ensure_ascii=False))
    p('Datos: ' + m['datos'] + '. ' + m['aleatoriedad'])
    p('Parámetros efectivos SCIP (observados): ' + json.dumps(
        [r['parametros_scip'] for c in datos['casos'] for r in c['modelos']][:1], ensure_ascii=False))
    p('Comando: ' + m['reproducir'])
    p('Único archivo persistente de resultados tras una ejecución correcta: informe.docx. '
      'Cada ejecución crea una carpeta nueva y conserva los informes anteriores y sus notas. '
      'La validación contrasta todo el contenido con los datos en memoria y cada relación de imagen '
      'con el PNG original; la limpieza posterior no altera este documento. '
      'Los fallos de creación, validación o limpieza se comunican por consola y salida 1, '
      'conservando los diagnósticos disponibles. La integridad interna no acredita por sí sola el diseño de páginas.')
    p('Dependencias existentes de Word: python-docx, lxml y Pillow. No se instalan dependencias al ejecutar.')
    h(2, 'Anexo de trazabilidad y configuración exacta')
    tabla(['Campo', 'Tipo', 'Valor exacto'], list(detalle_exacto({k: v for k, v in m.items()
        if k not in ('diff_relevante', 'fuentes_no_versionadas')})))
    h(3, 'Diff relevante de archivos versionados')
    b.append(('code', m['diff_relevante'] or '(sin diferencias versionadas)'))
    h(3, 'Fuentes relevantes no versionadas')
    for ruta, contenido in m['fuentes_no_versionadas'].items():
        h(4, ruta)
        b.append(('code', contenido))
    h(3, 'Catálogo completo y selección efectiva')
    tabla(['Campo', 'Tipo', 'Valor exacto'], list(detalle_exacto(
        {k: v for k, v in datos.items() if k not in ('casos', 'metadatos', 'artefactos')})))
    comentario('Observaciones generales del usuario')
    return b


def escribir_informes(datos, carpeta):
    """Único informe persistente: Word editable, sin sidecars de resultados."""
    bloques = bloques_informe(datos)
    doc = Document()
    sec = doc.sections[0]
    # A3 horizontal deja espacio a N=5 sin reducir las etiquetas a miniaturas.
    sec.page_width, sec.page_height = Mm(420), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(12)
    sec.left_margin = sec.right_margin = Mm(14)
    doc.styles['Normal'].font.name = 'Arial'
    doc.styles['Normal'].font.size = Pt(11)
    doc.core_properties.title = 'SPEC-006C v0.6 — ' + datos['id']
    for bloque in bloques:
        tipo = bloque[0]
        if tipo == 'h':
            _, nivel, texto = bloque
            doc.add_heading(texto, nivel)
        elif tipo == 'p':
            doc.add_paragraph(bloque[1])
        elif tipo == 'code':
            parrafo = doc.add_paragraph()
            parrafo.paragraph_format.space_after = Pt(4)
            run = parrafo.add_run(bloque[1])
            run.font.name = 'Consolas'
            run.font.size = Pt(7)
        elif tipo == 'table':
            _, cabecera, filas = bloque
            if not filas: continue
            t = doc.add_table(rows=1, cols=len(cabecera))
            t.style = 'Table Grid'
            # Si las operaciones continúan en otra página, repetir la cabecera.
            from docx.oxml import OxmlElement
            t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
            for celda, texto in zip(t.rows[0].cells, cabecera): celda.text = str(texto)
            for fila in filas:
                for celda, texto in zip(t.add_row().cells, fila): celda.text = str(texto)
            for fila in t.rows:
                for celda in fila.cells:
                    for parrafo in celda.paragraphs:
                        parrafo.paragraph_format.space_after = Pt(0)
                        for run in parrafo.runs:
                            run.font.size = Pt(8)
        elif tipo == 'image':
            _, ruta, leyenda = bloque
            # Una figura completa por página, con pie nativo y editable.
            from PIL import Image
            imagen = ruta_imagen(carpeta, ruta)
            with Image.open(imagen) as img: ancho, alto = img.size
            escala = min(15.3 / ancho, 9.6 / alto)
            doc.add_page_break()
            doc.add_picture(str(imagen), width=Inches(ancho * escala))
            doc.add_paragraph(leyenda, style='Caption')
            doc.add_page_break()
        elif tipo == 'comment':
            # Párrafos nativos vacíos: el propietario puede escribir/comentar.
            for _ in range(3): doc.add_paragraph('')
        elif tipo == 'break':
            doc.add_page_break()
    with (carpeta / 'informe.docx').open('xb') as destino:
        doc.save(destino)


def verificar_artefactos(datos, carpeta, comprobar_png=True):
    """Integridad reproducible, independiente de una inspección visual humana."""
    from PIL import Image
    from io import BytesIO
    from docx.oxml.ns import qn
    from lxml import etree
    def exigir(condicion, mensaje):
        # La puerta de limpieza también debe operar con python -O.
        if not condicion:
            raise AssertionError(mensaje)
    doc = Document(carpeta / 'informe.docx')
    imagenes = [r for c in datos['casos'] for r in c['modelos'] if r['grafico']]
    esperadas = sum(r.get('resultado_dto') is not None for c in datos['casos'] for r in c['modelos'])
    exigir(len(imagenes) == esperadas, 'Faltan figuras de soluciones disponibles')
    exigir(len(doc.inline_shapes) == len(imagenes), 'Número de imágenes incrustadas incorrecto')
    for figura, resultado in zip(doc.inline_shapes, imagenes):
        blips = figura._inline.xpath('.//a:blip')
        exigir(len(blips) == 1 and blips[0].get(qn('r:link')) is None, 'Imagen ausente o vinculada')
        relacion = doc.part.rels[blips[0].get(qn('r:embed'))]
        exigir(not relacion.is_external and relacion.reltype.endswith('/image'), 'Relación de imagen inválida')
        contenido = relacion.target_part.blob
        exigir(hashlib.sha256(contenido).hexdigest() == resultado['grafico_sha256'], 'Imagen distinta al resultado')
        with Image.open(BytesIO(contenido)) as imagen:
            exigir(min(imagen.size) >= 1500, 'Resolución de imagen insuficiente')
            exigir(tuple(imagen.size) == tuple(resultado['grafico_dimensiones']), 'Dimensiones de imagen distintas')
            imagen.verify()
        if comprobar_png:
            exigir(ruta_imagen(carpeta, resultado['grafico']).read_bytes() == contenido, 'PNG y Word no coinciden')
    with ZipFile(carpeta / 'informe.docx') as z:
        exigir(z.testzip() is None, 'Contenedor DOCX corrupto')
        for ruta in z.namelist():
            if ruta.endswith('.rels'):
                for relacion in etree.fromstring(z.read(ruta)):
                    if relacion.get('Type', '').endswith('/image'):
                        exigir(relacion.get('TargetMode') != 'External', 'Vínculo externo de imagen')
    texto = '\n'.join(p.text for p in doc.paragraphs)
    bloques = bloques_informe(datos)
    for bloque in bloques:
        if bloque[0] == 'h':
            exigir(bloque[2] in texto, 'Falta sección del informe')
        if bloque[0] in ('p', 'code'):
            exigir(bloque[1] in texto, 'Falta contenido del informe')
        if bloque[0] == 'image':
            exigir(bloque[2] in texto, 'Falta pie de figura')
    tablas_esperadas = [b for b in bloques if b[0] == 'table' and b[2]]
    exigir(len(doc.tables) == len(tablas_esperadas), 'Número de tablas incorrecto')
    for tabla, bloque in zip(doc.tables, tablas_esperadas):
        exigir([[c.text for c in f.cells] for f in tabla.rows] == [bloque[1], *bloque[2]],
               'Tabla distinta de los datos en memoria')
    for i, parrafo in enumerate(doc.paragraphs):
        if parrafo.text in ('Comentarios del usuario', 'Observaciones generales del usuario'):
            exigir([p.text for p in doc.paragraphs[i + 1:i + 4]] == ['', '', ''], 'Falta espacio editable de comentarios')
    exigir(all(p.style.name.startswith('Heading') for p in doc.paragraphs
               if p.text.startswith('Experimento ') or p.text == 'Comentarios del usuario'), 'Estilos de título incorrectos')
    exigir(bool(doc.tables), 'Faltan tablas editables')
    exigir(not (carpeta / 'informe.md').exists(), 'Se ha generado Markdown')
    exigir(not (carpeta / 'resultados.json').exists(), 'Se ha generado JSON')
    return dict(png_generados=len(imagenes), docx_imagenes=len(doc.inline_shapes),
                tablas_editables=len(doc.tables), integridad='pass',
                revision_visual='Requiere revisión externa de renderizado; no deducida de la integridad ZIP.')


def limpiar_imagenes(datos, carpeta):
    """Eliminar solo PNG propios, después de validar el documento completo."""
    if datos.get('artefactos', {}).get('integridad') != 'pass':
        raise RuntimeError('No se puede limpiar sin verificar el Word')
    temporal = carpeta / '_imagenes_temporales'
    if temporal.is_symlink() or temporal.resolve().parent != carpeta.resolve():
        raise RuntimeError('Directorio temporal fuera de la ejecución')
    propias = [ruta_imagen(carpeta, r['grafico']) for c in datos['casos']
               for r in c['modelos'] if r['grafico']]
    if set(temporal.iterdir()) != set(propias):
        raise RuntimeError('El directorio temporal contiene archivos no registrados; se conserva')
    for ruta in propias:
        if ruta.is_symlink() or ruta.resolve().parent != temporal.resolve():
            raise RuntimeError('PNG fuera del directorio temporal propio')
    for ruta in propias:
        ruta.unlink()
    temporal.rmdir()
    if set(carpeta.iterdir()) != {carpeta / 'informe.docx'}:
        raise RuntimeError('La salida contiene archivos adicionales; no se eliminan archivos ajenos')


def ejecutar(experimentos, objetivos, base=BASE_SALIDA):
    meta = metadatos()  # Sin carpeta persistente si el entorno es inválido.
    carpeta = nueva_carpeta(base)
    inicio = time.perf_counter()
    datos = dict(id=carpeta.name, inicio_utc=datetime.now(timezone.utc).isoformat(),
                 metadatos=meta, catalogo=serializar(CATALOGO),
                 seleccion=dict(experimentos=experimentos, objetivos=objetivos),
                 casos=[], estado='en curso')
    print(f'Salida: {carpeta}', flush=True)
    for exp in CATALOGO:
        if exp.numero not in experimentos: continue
        for i, modo in enumerate(MODOS, 1):
            if modo not in objetivos: continue
            caso = dict(id=f'{exp.numero:02d}.{i}', experimento=exp.id, modo=modo,
                        modelos=[], errores=[], veredicto='bloqueo', comparacion='Pendiente')
            vivos = []
            for clase in (DifferencesSolver, FullDifferencesSolver):
                print(f'{caso["id"]} {modo} — {clase.__name__}: resolviendo', flush=True)
                r, vivo = resolver_modelo(exp, modo, clase)
                caso['modelos'].append(r)
                vivos.append(vivo)
                print(f'  {r["status"]}; objetivo={r.get("objetivo")}; auditado={r["validado"]}', flush=True)
            caso['veredicto'], caso['comparacion'] = comparar(caso['modelos'], exp)
            dibujar_pareja(caso, vivos, carpeta)
            datos['casos'].append(caso)
            print(f'{caso["id"]}: {caso["veredicto"]}', flush=True)
    exitos = ('pass', 'óptimo alternativo', 'infactibilidad esperada')
    datos['estado'] = 'pass' if all(c['veredicto'] in exitos for c in datos['casos']) else 'fail'
    datos['fin_utc'] = datetime.now(timezone.utc).isoformat()
    datos['segundos'] = time.perf_counter() - inicio
    try:
        escribir_informes(datos, carpeta)
        datos['artefactos'] = verificar_artefactos(datos, carpeta)
        limpiar_imagenes(datos, carpeta)
    except Exception as exc:
        datos['estado'] = 'fail'
        datos['error_informes'] = dict(tipo=type(exc).__name__, mensaje=str(exc), traza=traceback.format_exc())
        print(f'Error de informe/limpieza; diagnóstico conservado en {carpeta}:\n' +
              traceback.format_exc(), file=sys.stderr)
    print(f'Estado global: {datos["estado"]}. {len(datos["casos"])} casos. {carpeta}', flush=True)
    return datos, carpeta


def autotest():
    """Pruebas del runner y del dibujo; toda salida vive en TemporaryDirectory."""
    class PruebasRunner(unittest.TestCase):
        def test_catalogo_filtros_y_decimal(self):
            self.assertEqual([e.numero for e in CATALOGO], list(range(1, 13)))
            self.assertEqual(serializar(D('1.25000')), '1.25000')
            args = argumentos(['--experimentos', '01', '06', '--objetivos', 'SUMA'])
            self.assertEqual(args.experimentos, [1, 6])
            self.assertEqual(MODOS.index(args.objetivos[0]) + 1, 2)

        def test_preparaciones_independientes(self):
            for exp in CATALOGO:
                a = preparar(exp, 'FINAL', DifferencesSolver)
                b = preparar(exp, 'FINAL', FullDifferencesSolver)
                self.assertEqual(a[1:], b[1:])
                self.assertIsNot(a[0]._precio_inicial, b[0]._precio_inicial)
                if a[0]._posiciones_pasadas:
                    self.assertIsNot(a[0]._posiciones_pasadas[0], b[0]._posiciones_pasadas[0])

        def test_error_modelo_continuacion(self):
            with patch.object(observador, 'resolver_observando', side_effect=RuntimeError('fallo controlado')):
                r, vivo = resolver_modelo(CATALOGO[8], 'FINAL', DifferencesSolver)
            self.assertEqual(r['status'], 'ERROR')
            self.assertFalse(r['validado'])
            self.assertIsNone(vivo)
            self.assertIn('fallo controlado', r['errores'][0]['mensaje'])
            correcto, _ = resolver_modelo(CATALOGO[8], 'FINAL', FullDifferencesSolver)
            self.assertTrue(correcto['validado'])

        def test_runner_fallido_conserva_informes_y_continua(self):
            real = observador.resolver_observando
            llamadas = 0
            def fallar_una_vez(*args, **kwargs):
                nonlocal llamadas
                llamadas += 1
                if llamadas == 1:
                    raise RuntimeError('primer modelo bloqueado de forma controlada')
                return real(*args, **kwargs)
            with tempfile.TemporaryDirectory(prefix='modelo_006c_error_') as temporal:
                with patch.object(observador, 'resolver_observando', side_effect=fallar_una_vez):
                    datos, carpeta = ejecutar([9, 11], ['FINAL'], Path(temporal))
                self.assertEqual(llamadas, 4)
                self.assertEqual(datos['estado'], 'fail')
                self.assertEqual(datos['casos'][0]['veredicto'], 'fail')
                self.assertEqual(datos['casos'][1]['veredicto'], 'infactibilidad esperada')
                self.assertEqual(datos['artefactos']['png_generados'], 1)
                self.assertTrue((carpeta / 'informe.docx').exists())
                self.assertIn('primer modelo bloqueado', '\n'.join(
                    p.text for p in Document(carpeta / 'informe.docx').paragraphs))
                self.assertEqual({p.name for p in carpeta.iterdir()}, {'informe.docx'})

        def test_dibujo_escenario_y_compatibilidad(self):
            from lp_model.resultado import ProblemaSolver, ResultadoSolver, MagnitudesEscenario
            p = ProblemaSolver(cotizacion('1.25000'), (cotizacion('1.25100'),),
                               (cotizacion('1.24900'),), (999,), (-5.6,), (),
                               uso_trayectorias={'a': 'ignorada', 'f': 'suelo'})
            # EQa incumple Tf; EQf cumple: el texto debe ser verde y usar EQf.
            s = ResultadoSolver(0, 0, 0, 0,
                {(1, 'a'): MagnitudesEscenario(0, 0, -10, eq_sin_redondear=-10),
                 (1, 'f'): MagnitudesEscenario(0, 0, -5.6, eq_sin_redondear=-5.6000001)}, ())
            try:
                vieja = ForexDrawing().draw(p, s, mostrar=False)
                nueva = ForexDrawing().draw(p, s, mostrar=False, escenario_trayectoria='f')
                self.assertEqual(len(vieja.axes), 3)
                self.assertEqual(len(nueva.axes), 3)
                self.assertEqual(len(nueva.axes[2].texts), 2)
                self.assertIn('Ta 999.00 (ignorada)', nueva.axes[2].texts[0].get_text())
                etiqueta = nueva.axes[2].texts[1]
                self.assertIn('EQf', etiqueta.get_text())
                self.assertIn('>= Tf', etiqueta.get_text())
                self.assertEqual(etiqueta.get_color(), ForexDrawing._COLOR_TRAYECTORIA_OK)
            finally:
                plt.close('all')

        def test_informes_temporales_y_no_sobrescritura(self):
            with tempfile.TemporaryDirectory(prefix='modelo_006c_') as temporal:
                base = Path(temporal)
                datos, primera = ejecutar([9, 10, 11, 12], list(MODOS), base)
                self.assertEqual(datos['estado'], 'pass')
                self.assertEqual(len(datos['casos']), 12)
                self.assertEqual(datos['artefactos']['png_generados'], 12)
                self.assertEqual({p.name for p in primera.iterdir()}, {'informe.docx'})
                self.assertEqual(len(plt.get_fignums()), 0)
                doc = Document(primera / 'informe.docx')
                doc.add_paragraph('Comentario manual que debe conservarse')
                doc.save(primera / 'informe.docx')
                antes = hashlib.sha256((primera / 'informe.docx').read_bytes()).hexdigest()
                otros, segunda = ejecutar([9], ['SUMA'], base)
                self.assertNotEqual(primera, segunda)
                self.assertEqual(otros['casos'][0]['id'], '09.2')
                self.assertEqual(antes, hashlib.sha256((primera / 'informe.docx').read_bytes()).hexdigest())
                self.assertIn('Comentario manual que debe conservarse',
                              '\n'.join(p.text for p in Document(primera / 'informe.docx').paragraphs))
                self.assertEqual(verificar_artefactos(otros, segunda, comprobar_png=False)['integridad'], 'pass')

        def test_none_cero_ignorado_y_formulacion_identica(self):
            for clase in (DifferencesSolver, FullDifferencesSolver):
                protos, resultados = [], []
                for trayectoria in (None, ('0',), ('999',)):
                    exp = replace(CATALOGO[8], trayectoria_acierto=trayectoria)
                    modelo, entrada, ta, tf, bn = preparar(exp, 'FINAL', clase)
                    r = observador.resolver_observando(modelo, bn, ta=ta, tf=tf)
                    self.assertIs(r['argumentos']['trayectoria_acierto'], ta)
                    ctx = r['ctx']
                    protos.append(ctx.lp.ExportModelAsLpFormat(False))
                    resultados.append(r['par'][1])
                    self.assertEqual(entrada['trayectoria_acierto'], serializar(trayectoria))
                    valor = trayectoria_en(entrada['trayectoria_acierto'], 1, 'ignorada')
                    self.assertEqual(valor, '- (sin trayectoria)' if trayectoria is None
                                     else f'{float(trayectoria[0]):.2f} (ignorada)')
                self.assertTrue(all(p == protos[0] for p in protos))
                self.assertTrue(all(r == resultados[0] for r in resultados))
                with self.assertRaisesRegex(ValueError, 'trayectoria_fallo'):
                    observador.resolver_observando(modelo, bn, ta=None, tf=None)

        def test_fallos_de_creacion_validacion_y_limpieza_conservan_png(self):
            for etapa in ('escribir_informes', 'verificar_artefactos', 'limpiar_imagenes'):
                with self.subTest(etapa=etapa), tempfile.TemporaryDirectory(prefix='modelo_006c_fallo_') as temporal:
                    with patch.dict(globals(), {etapa: Mock(side_effect=OSError('fallo simulado ' + etapa))}):
                        datos, carpeta = ejecutar([9], ['FINAL'], Path(temporal))
                    self.assertEqual(datos['estado'], 'fail')
                    self.assertIn(etapa, datos['error_informes']['mensaje'])
                    self.assertEqual(len(list((carpeta / '_imagenes_temporales').glob('*.png'))), 2)
                    self.assertFalse((carpeta / 'informe.md').exists())
                    self.assertFalse((carpeta / 'resultados.json').exists())

        def test_no_borrar_png_ajeno_ni_ejecucion_anterior(self):
            escribir_real = escribir_informes
            def con_ajeno(datos, carpeta):
                escribir_real(datos, carpeta)
                (carpeta / '_imagenes_temporales' / 'ajeno.png').write_bytes(b'archivo del usuario')
            with tempfile.TemporaryDirectory(prefix='modelo_006c_ajeno_') as temporal:
                base = Path(temporal)
                anterior = base / 'anterior'
                anterior.mkdir()
                (anterior / 'informe.docx').write_bytes(b'Word previo con comentarios')
                with patch.dict(globals(), escribir_informes=con_ajeno):
                    datos, carpeta = ejecutar([9], ['FINAL'], base)
                self.assertEqual(datos['estado'], 'fail')
                self.assertEqual((anterior / 'informe.docx').read_bytes(), b'Word previo con comentarios')
                self.assertEqual((carpeta / '_imagenes_temporales' / 'ajeno.png').read_bytes(), b'archivo del usuario')
                self.assertEqual(len(list((carpeta / '_imagenes_temporales').glob('*.png'))), 3)

        def test_word_deduplica_imagenes_y_detecta_contenido_alterado(self):
            dibujar_real = dibujar_pareja
            def duplicar(caso, vivos, carpeta):
                dibujar_real(caso, vivos, carpeta)
                primero, segundo = caso['modelos']
                # Fixture sintético explícito para probar deduplicación del contenedor.
                ruta_imagen(carpeta, segundo['grafico']).write_bytes(ruta_imagen(carpeta, primero['grafico']).read_bytes())
                segundo['grafico_sha256'] = primero['grafico_sha256']
                segundo['grafico_dimensiones'] = primero['grafico_dimensiones']
            with tempfile.TemporaryDirectory(prefix='modelo_006c_zip_') as temporal:
                with patch.dict(globals(), dibujar_pareja=duplicar):
                    datos, carpeta = ejecutar([9], ['FINAL'], Path(temporal))
                self.assertEqual(datos['estado'], 'pass')
                with ZipFile(carpeta / 'informe.docx') as z:
                    self.assertEqual(len([n for n in z.namelist() if n.startswith('word/media/')]), 1)
                doc = Document(carpeta / 'informe.docx')
                original = (carpeta / 'informe.docx').read_bytes()
                doc.tables[0].cell(0, 0).text = 'dato alterado'
                doc.save(carpeta / 'informe.docx')
                with self.assertRaises(AssertionError):
                    verificar_artefactos(datos, carpeta, comprobar_png=False)
                from io import BytesIO
                from docx.oxml.ns import qn
                for corrupcion in ('imagen ausente', 'enlace externo'):
                    doc = Document(BytesIO(original))
                    inline = doc.inline_shapes[0]._inline
                    if corrupcion == 'imagen ausente':
                        inline.getparent().remove(inline)
                    else:
                        inline.xpath('.//a:blip')[0].set(qn('r:link'), 'rIdExterno')
                    doc.save(carpeta / 'informe.docx')
                    with self.assertRaises(AssertionError):
                        verificar_artefactos(datos, carpeta, comprobar_png=False)

    resultado = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PruebasRunner))
    return 0 if resultado.wasSuccessful() else 1


def argumentos(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--experimentos', nargs='+', type=int,
                        choices=[e.numero for e in CATALOGO], default=[e.numero for e in CATALOGO])
    parser.add_argument('--objetivos', nargs='+', choices=MODOS, default=list(MODOS))
    parser.add_argument('--autotest', action='store_true', help='Pruebas internas con informes temporales, sin ventanas ni runs persistentes')
    return parser.parse_args(argv)


def main(argv=None):
    args = argumentos(argv)
    try:
        cargar_dependencias()
    except Exception as exc:
        print(f'Error de entorno: {type(exc).__name__}: {exc}. Use env311 y PYTHONPATH=src.', file=sys.stderr)
        return 2
    if args.autotest:
        return autotest()
    try:
        datos, _ = ejecutar(args.experimentos, args.objetivos)
        return 0 if datos['estado'] == 'pass' else 1
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
