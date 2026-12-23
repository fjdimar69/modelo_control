"""SPEC-010: campañas SUBE/BAJA con una estrategia configurada por el llamador.

Importar este módulo no resuelve problemas, crea archivos ni abre aplicaciones.
Uso programático y configuración de referencia: docs/evaluation_engine.md.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
import importlib.util
from itertools import product
from math import isfinite
from numbers import Real
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Callable, TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

if TYPE_CHECKING:
    from common import Price
    from lp_model.differences_solver_estrategias import SolverEstrategia


DEFAULT_RESULTS_DIR = Path(__file__).resolve().parent / 'resultados' / 'evaluaciones'
TOL = 1e-6


@dataclass(frozen=True)
class Scenario:
    id: str
    directions: tuple[str, ...]


@dataclass(frozen=True)
class WordOpening:
    requested: bool
    sent: bool = False
    method: str | None = None
    error: str | None = None
    # Lanzar Word no demuestra que su ventana ya muestre el documento.
    confirmed: bool = False


@dataclass(frozen=True)
class EvaluationResult:
    report_path: Path
    expected_cases: int
    executed_cases: int
    status_counts: dict[str, int]
    cases: tuple[dict, ...]
    word_opening: WordOpening


def _horizon(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError('horizon debe ser un entero positivo.')
    if value < 1:
        raise ValueError('horizon debe ser mayor que cero.')
    return value


def generate_scenarios(horizon: int) -> tuple[Scenario, ...]:
    """Los 2**N caminos, con SUBE antes que BAJA; nunca son ramas de fallo."""
    _horizon(horizon)
    return tuple(Scenario(f'S{i:02d}', directions) for i, directions in enumerate(
        product(('SUBE', 'BAJA'), repeat=horizon), 1))


@lru_cache(maxsize=1)
def _dependencies():
    # La carga es perezosa para que importar el motor no active Matplotlib.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from docx import Document
    from docx.shared import Mm, Pt
    from common import Price
    from drawing.forex_drawing import ForexDrawing
    from lp_model.differences_solver import DifferencesSolver
    from lp_model import differences_solver_estrategias as strategies
    from lp_model.posiciones import CompraPasada, VentaPasada
    from ortools.linear_solver import pywraplp

    # Reutilización directa de escritura, verificación y limpieza de SPEC-006F.
    # No se llama a cargar(), prevalidar(), resolver() ni main() del anterior.
    spec = importlib.util.spec_from_file_location('_evaluation_word_reference',
        Path(__file__).with_name('experimentos_seis_trayectorias_fallo.py'))
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    reference.Document, reference.Mm, reference.Pt = Document, Mm, Pt
    return SimpleNamespace(plt=plt, Document=Document, Price=Price,
        ForexDrawing=ForexDrawing, DifferencesSolver=DifferencesSolver,
        strategies=strategies, CompraPasada=CompraPasada, VentaPasada=VentaPasada,
        Solver=pywraplp.Solver, reference=reference)


def _real(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f'{name} debe ser un número real.')
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f'{name} no es representable como float finito.') from exc
    if not isfinite(result):
        raise ValueError(f'{name} debe ser finito.')
    return result


def _price_value(value, name):
    if not isinstance(value, Decimal):
        raise TypeError(f'{name} debe ser Decimal, en unidades de precio.')
    if not value.is_finite():
        raise ValueError(f'{name} debe ser finito.')
    return value


def _trajectory(value, horizon, name):
    if value is None:
        return None
    if (not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray))
            or len(value) != horizon):
        raise ValueError(f'{name} debe ser una secuencia de {horizon} valores o None.')
    # Solo contrato común: signos y uso de None pertenecen a la estrategia.
    for entry in value:
        _real(entry, name)
    return tuple(value)


def _copy_positions(positions, deps):
    copies = []
    for pos in positions:
        if type(pos) not in (deps.CompraPasada, deps.VentaPasada):
            raise TypeError('posiciones_pasadas requiere CompraPasada o VentaPasada.')
        _price_value(pos.open, 'apertura anterior')
        lots = _real(pos.lots_max, 'lotes pendientes')
        if lots <= 0 or abs(lots / .01 - round(lots / .01)) > 1e-6:
            raise ValueError('Los lotes pendientes deben ser positivos y múltiplos de .01.')
        copies.append(type(pos)(pos.ticket, pos.name, pos.open, lots))
    return copies


def _validate(strategy, horizon, ta, tf, initial_price, R, spread, lots_max,
              pip_size, posiciones_pasadas, bn_acumulado, solver_name,
              open_word, strategy_label, strategy_factory, deps):
    _horizon(horizon)
    if not isinstance(strategy, deps.strategies.SolverEstrategia):
        raise TypeError('strategy debe ser una instancia configurada de SolverEstrategia.')
    if strategy_factory is not None and not callable(strategy_factory):
        raise TypeError('strategy_factory debe ser una factoría o None.')
    known = tuple(getattr(deps.strategies, name) for name in (
        'EstrategiaCustom', 'EstrategiaMaximizarAcierto', 'EstrategiaMaximinFallo',
        'EstrategiaMaximizarEquityConTrayectoriaFallo', 'EstrategiaMaxFallo'))
    if type(strategy) not in known and strategy_factory is None:
        raise ValueError('Una estrategia externa requiere strategy_factory para aislar su estado.')
    if not isinstance(initial_price, deps.Price):
        raise TypeError('initial_price debe ser common.Price.')
    bid = _price_value(initial_price.bid, 'bid inicial')
    ask = _price_value(initial_price.ask, 'ask inicial')
    _price_value(R, 'R')
    _price_value(spread, 'spread')
    if R < 0 or spread < 0 or ask - bid != spread:
        raise ValueError('R/spread deben ser no negativos y ask-bid debe coincidir con spread.')
    # Las posiciones del solver usan constantes internas, pese a sus argumentos.
    # No anunciar una escala o un límite que el modelo actual no aplica.
    if _real(lots_max, 'lots_max') != .1:
        raise ValueError('El modelo actual solo aplica lots_max=0.10.')
    if _price_value(pip_size, 'pip_size') != Decimal('.00001'):
        raise ValueError('El modelo actual solo aplica pip_size=0.00001; rejilla de lotes .01.')
    bn = _real(bn_acumulado, 'bn_acumulado')
    if not isinstance(open_word, bool):
        raise TypeError('open_word debe ser booleano.')
    if strategy_label is not None and not isinstance(strategy_label, str):
        raise TypeError('strategy_label debe ser texto descriptivo o None.')
    if not isinstance(solver_name, str) or not solver_name:
        raise ValueError('solver_name debe identificar un backend disponible.')
    # Comprobar disponibilidad sin construir ni resolver un problema.
    backend = {'SCIP': deps.Solver.SCIP_MIXED_INTEGER_PROGRAMMING,
               'CBC': deps.Solver.CBC_MIXED_INTEGER_PROGRAMMING,
               'SAT': deps.Solver.SAT_INTEGER_PROGRAMMING}
    if solver_name not in backend or not deps.Solver.SupportsProblemType(backend[solver_name]):
        raise ValueError('Backend MILP no disponible o no admitido por el motor: '+solver_name)
    ta, tf = _trajectory(ta, horizon, 'Ta'), _trajectory(tf, horizon, 'Tf')
    positions = _copy_positions(posiciones_pasadas, deps)
    return ta, tf, deps.Price(bid, ask), positions, bn


def _build_prices(initial_price, R, spread, directions, deps):
    # Misma construcción que preparar() del experimento de referencia.
    aciertos, fallos, previous = [], [], initial_price.bid
    for direction in directions:
        movement = R if direction == 'SUBE' else -R
        current, failure = previous + movement, previous - movement
        aciertos.append(deps.Price(current, current + spread))
        fallos.append(deps.Price(failure, failure + spread))
        previous = current
    return aciertos, fallos


def _call_solver(model, ta, tf, bn):
    """Observar una única Solve real; no sustituir el cálculo ni el objetivo."""
    observed = {'calls': 0, 'status': None, 'context': None}
    original_build = model._build_model
    with ExitStack() as stack:
        def build(*args, **kwargs):
            ctx = original_build(*args, **kwargs)
            observed['context'] = ctx
            original_solve = ctx.lp.Solve
            def solve(*a, **kw):
                observed['calls'] += 1
                observed['status'] = original_solve(*a, **kw)
                return observed['status']
            stack.enter_context(patch.object(ctx.lp, 'Solve', side_effect=solve))
            return ctx
        stack.enter_context(patch.object(model, '_build_model', side_effect=build))
        observed['pair'] = model.solve(ta, tf, bn_acumulado=bn)
    return observed


def _draw(row, folder, deps):
    before = set(deps.plt.get_fignums())
    try:
        figure = deps.ForexDrawing().draw(row['problem'], row['result'],
            titulo=row['titulo'] + (' · FACTIBLE NO ÓPTIMA' if row['solver_status'] == 'FEASIBLE' else ''),
            mostrar=False, tolerancia_equity=TOL)
        path = folder / '_imagenes_temporales' / (row['id'] + '.png')
        figure.savefig(path, dpi=150)
        from PIL import Image
        import hashlib
        with Image.open(path) as img:
            dimensions = img.size
            img.verify()
        if min(dimensions) < 1500:
            raise ValueError('Imagen de resolución insuficiente según el formato de referencia.')
        row.update(imagen=path, dimensiones=dimensions,
                   sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    finally:
        for number in set(deps.plt.get_fignums()) - before:
            deps.plt.close(number)


def _resolve_case(model, scenario, ta, tf, bn, title, folder, deps):
    row = dict(id=scenario.id, directions=scenario.directions, titulo=title,
               status='ERROR', solver_status='ERROR', motivo='', imagen=None,
               calls=0, problem=None, result=None, graphic_error=None)
    try:
        observation = _call_solver(model, ta, tf, bn)
        row['calls'] = observation['calls']
        status = observation['status']
        names = {getattr(deps.Solver, n): n for n in (
            'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNBOUNDED', 'ABNORMAL',
            'MODEL_INVALID', 'NOT_SOLVED') if hasattr(deps.Solver, n)}
        row['solver_status'] = row['status'] = names.get(status, f'UNKNOWN ({status})')
        if row['calls'] != 1:
            raise RuntimeError('El caso no realizó exactamente una llamada al backend.')
        usable = status in (deps.Solver.OPTIMAL, deps.Solver.FEASIBLE)
        pair = observation['pair']
        if not usable:
            if pair is not None:
                raise RuntimeError('El solver devolvió datos de solución sin estado utilizable.')
            row['motivo'] = 'sin solución utilizable; sin gráfico'
            return row
        if pair is None:
            raise RuntimeError('Faltan datos de una solución declarada utilizable.')
        ctx = observation['context']
        if not ctx.lp.VerifySolution(TOL, False):
            raise RuntimeError('La solución del backend no supera VerifySolution.')
        row['problem'], row['result'] = pair
        row['objective'] = ctx.lp.Objective().Value()
        row['best_bound'] = ctx.lp.Objective().BestBound()
        row['equities'] = {key: value.solution_value() for key, value in ctx.EQ.items()}
        if not all(isfinite(v) for v in (*row['equities'].values(), row['objective'])):
            raise RuntimeError('Magnitudes de solución no finitas.')
        try:
            _draw(row, folder, deps)
        except Exception as exc:
            row.update(status='ERROR_GRAFICO', imagen=None,
                       graphic_error=f'{type(exc).__name__}: {exc}',
                       motivo=f'{row["solver_status"]}; error gráfico: {type(exc).__name__}: {exc}')
    except Exception as exc:
        row.update(status='ERROR', motivo=f'{type(exc).__name__}: {exc}', imagen=None)
    return row


def _write_report(rows, folder, header, deps):
    deps.reference.escribir_word(rows, folder)
    # El formato y contenido por caso son los originales. Solo se parametrizan
    # el encabezado/propiedades que la referencia fijaba a su propia campaña.
    path = folder / 'informe.docx'
    doc = deps.Document(path)
    doc.sections[0].header.paragraphs[0].text = header
    doc.core_properties.title = 'Evaluación de estrategia — DifferencesSolver'
    doc.save(path)


def _verify_report(rows, folder, deps):
    deps.reference.verificar_word(rows, folder)
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Identificadores de casos repetidos.')
    doc = deps.Document(folder / 'informe.docx')
    breaks = doc.element.xpath('.//w:br[@w:type="page"]')
    if len(breaks) != max(0, len(rows) - 1):
        raise ValueError('Número incorrecto de separaciones de página.')


def _clean_images(rows, folder, deps):
    # La referencia rechaza extensiones ajenas. Añadimos además identidad:
    # ni siquiera otro PNG, fuera de los nombres emitidos por estos casos,
    # pertenece al motor aunque aparezca en su directorio exclusivo.
    owned_names = {row['id'] + '.png' for row in rows}
    if any(path.name not in owned_names for path in (folder / '_imagenes_temporales').iterdir()):
        raise ValueError('Archivo temporal ajeno; no se elimina ningún gráfico.')
    deps.reference.limpiar(rows, folder)


def _find_word():
    if os.name != 'nt':
        return None
    import winreg
    key = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as handle:
                candidate = Path(winreg.QueryValue(handle, None))
                if candidate.is_file():
                    return candidate
        except OSError:
            pass
    for variable in ('ProgramFiles', 'ProgramFiles(x86)'):
        base = os.environ.get(variable)
        if base:
            candidate = Path(base) / 'Microsoft Office/root/Office16/WINWORD.EXE'
            if candidate.is_file():
                return candidate
    return None


def _open_word(path):
    path = path.resolve(strict=True)
    try:
        executable = _find_word()
        if executable is not None:
            subprocess.Popen([str(executable), str(path)], shell=False)
            return WordOpening(True, True, str(executable))
        if os.name == 'nt':
            import winreg
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, '.docx') as key:
                association = winreg.QueryValue(key, None)
            if association.startswith('Word.Document'):
                os.startfile(str(path))
                return WordOpening(True, True, 'os.startfile; asociación Word')
        return WordOpening(True, error='No se localizó un mecanismo de apertura de Microsoft Word.')
    except Exception as exc:
        return WordOpening(True, error=f'{type(exc).__name__}: {exc}')


def evaluate(
    strategy: SolverEstrategia,
    horizon: int,
    success_trajectory: Sequence[float] | None,
    failure_trajectory: Sequence[float] | None,
    initial_price: Price,
    R: Decimal,
    spread: Decimal,
    *,
    lots_max: float,
    pip_size: Decimal,
    posiciones_pasadas=(),
    bn_acumulado: float = 0.0,
    solver_name: str = 'SCIP',
    results_dir: Path = DEFAULT_RESULTS_DIR,
    open_word: bool = True,
    strategy_label: str | None = None,
    strategy_factory: Callable[[], SolverEstrategia] | None = None,
) -> EvaluationResult:
    """Evalúa exactamente 2**N casos y genera un único Word verificado.

    La instancia recibida define íntegramente restricciones y objetivo. Las
    cinco clases existentes permiten reutilización. Para clases externas se
    exige una factoría que cree instancias nuevas con configuración equivalente;
    la equivalencia de configuración es responsabilidad del llamador.
    Errores globales/informe se propagan; los errores por caso se registran.
    La apertura fallida se informa sin invalidar un documento verificado.
    """
    deps = _dependencies()
    ta, tf, initial, positions, bn = _validate(strategy, horizon, success_trajectory,
        failure_trajectory, initial_price, R, spread, lots_max, pip_size,
        posiciones_pasadas, bn_acumulado, solver_name, open_word, strategy_label,
        strategy_factory, deps)
    # Preparar todos los modelos antes de crear resultados: errores globales o
    # de factoría no dejan una campaña iniciada ni copian objetos del backend.
    scenarios = generate_scenarios(horizon)
    models, strategies = [], []
    for scenario in scenarios:
        selected = strategy if strategy_factory is None else strategy_factory()
        if not isinstance(selected, deps.strategies.SolverEstrategia):
            raise TypeError('La factoría no devolvió SolverEstrategia.')
        if type(selected) is not type(strategy):
            raise TypeError('La factoría debe conservar la clase de la estrategia recibida.')
        if strategy_factory is not None and (selected is strategy or any(selected is s for s in strategies)):
            raise ValueError('La factoría debe devolver una instancia nueva por camino.')
        strategies.append(selected)
        model = deps.DifferencesSolver(spread=spread, estrategia=selected,
            solver_name=solver_name, lots_max=lots_max, pip_size=pip_size)
        aciertos, fallos = _build_prices(initial, R, spread, scenario.directions, deps)
        model.set_precio_inicial(deps.Price(initial.bid, initial.ask))
        model.set_precios(aciertos, fallos)
        model.add_posiciones_pasadas(_copy_positions(positions, deps))
        models.append(model)
    folder = Path(results_dir).expanduser().resolve() / (
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ_') + uuid4().hex[:8])
    folder.mkdir(parents=True, exist_ok=False)
    (folder / '_imagenes_temporales').mkdir()
    label = type(strategy).__name__ + (f' · {strategy_label}' if strategy_label else '')
    header = (f'DifferencesSolver · {label} · N={horizon} · bid0={initial.bid} · '
              f'R={R} · spread={spread} · lotes<={lots_max} · BN={bn}')
    print(f'Ejecución: {folder}\nCasos previstos: {len(scenarios)}\n{header}', flush=True)
    rows = []
    for scenario, model in zip(scenarios, models):
        title = (f'{scenario.id} · {"/".join(scenario.directions)} · '
                 f'{"sin previas" if not positions else str(len(positions))+" operaciones previas"} · '
                 f'Ta={None if ta is None else list(ta)} · Tf={None if tf is None else list(tf)}')
        row = _resolve_case(model, scenario, None if ta is None else list(ta),
            None if tf is None else list(tf), bn, title, folder, deps)
        rows.append(row)
        print(f'{len(rows)}/{len(scenarios)} {scenario.id}: solver={row["solver_status"]}; '
              f'caso={row["status"]} {row["motivo"]}', flush=True)
    try:
        _write_report(rows, folder, header, deps)
        _verify_report(rows, folder, deps)
        _clean_images(rows, folder, deps)
    except Exception:
        print(f'Informe no definitivo. Evidencia conservada en {folder}; no se abre Word.', flush=True)
        raise
    opening = _open_word(folder / 'informe.docx') if open_word else WordOpening(False)
    counts = dict(Counter(row['solver_status'] for row in rows))
    print(f'Casos ejecutados: {len(rows)}; estados: {counts}; '
          f'errores de caso: {sum(r["status"] == "ERROR" for r in rows)}; '
          f'errores gráficos: {sum(r["graphic_error"] is not None for r in rows)}', flush=True)
    print(f'Word verificado: {folder / "informe.docx"}\nApertura: {opening}', flush=True)
    return EvaluationResult(folder / 'informe.docx', len(scenarios), len(rows),
                            counts, tuple(rows), opening)
