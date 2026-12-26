"""SPEC-011B: campañas nominales pequeñas sobre BackTest real.

Importar este módulo no crea modelos, archivos ni ventanas. Las factorías reciben
la configuración matemática del llamador; el motor sólo ejecuta y observa.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
import importlib.util
from io import StringIO
from itertools import product
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable
from uuid import uuid4
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS = ROOT / 'experiments/002-backtest/resultados'
DIRECTIONS = ('SUBE', 'BAJA')


@dataclass(frozen=True)
class Config:
    strategy_factory: Callable[[], Any]
    failure_factory: Callable[[], Any] | None
    success_factory: Callable[[], Any] | None = None
    predictor_factory: Callable[[tuple[str, ...], D, D], Any] | None = None
    patterns: tuple[tuple[str, ...], ...] = (('SUBE',) * 5, ('BAJA',) * 5)
    paths: tuple[tuple[str, ...], ...] | None = None
    horizon: int = 5
    steps: int = 3
    history: int = 10
    initial_bid: D = D('1.25000')
    R: D = D('.00100')
    spread: D = D('.00012')
    pip_size: D = D('.00001')
    lots_max: float = .1
    solver_name: str = 'SCIP'
    t0: datetime = datetime(2026, 12, 24, 8)
    interval_minutes: int = 1


@dataclass(frozen=True)
class Scenario:
    id: str
    path: tuple[str, ...]
    pattern: tuple[str, ...]
    bids: tuple[D, ...]


@dataclass
class CaseResult:
    scenario: Scenario
    states: list[Any | None]
    statuses: list[str]
    incidents: list[str] = field(default_factory=list)
    # Se conservan las instancias para acreditar aislamiento y captura original.
    controller: Any = None
    backtest: Any = None
    console: str = ''


@dataclass
class Opening:
    requested: bool
    sent: bool = False
    method: str | None = None
    error: str | None = None
    confirmed: bool = False


@dataclass
class Block:
    id: str
    heading: str
    caption: str
    image: Path | None = None
    digest: str | None = None
    size: tuple[int, int] | None = None


@dataclass
class EvaluationResult:
    document: Path
    expected_scenarios: int
    expected_cycles: int
    cases: list[CaseResult]
    incidents: list[str]
    figures: int
    complete: bool
    opening: Any
    provenance: dict

    @property
    def attempted_cycles(self):
        return sum(sum(e is not None for e in c.states) for c in self.cases)

    @property
    def attempted_scenarios(self):
        return sum(any(e is not None for e in c.states) for c in self.cases)

    @property
    def statuses(self):
        return dict(Counter(s for c in self.cases for s in c.statuses))


def scenarios(config: Config, *, allow_large: bool = False) -> list[Scenario]:
    for name in ('horizon', 'steps', 'history', 'interval_minutes'):
        value = getattr(config, name)
        if type(value) is not int or value < 1:
            raise ValueError(f'{name} debe ser un entero positivo')
    for name in ('initial_bid', 'R', 'spread', 'pip_size'):
        value = getattr(config, name)
        if not isinstance(value, D) or not value.is_finite() or value <= 0:
            raise ValueError(f'{name} debe ser Decimal positivo finito')
    # Son constantes efectivas del modelo actual, no parámetros libres del MILP.
    if config.pip_size != D('.00001') or config.lots_max != .1:
        raise ValueError('El modelo vigente exige pip_size=.00001 y lots_max=.1 (rejilla .01)')
    if not config.patterns:
        raise ValueError('Debe seleccionarse al menos un patrón')
    for pattern in config.patterns:
        if len(pattern) != config.horizon or any(d not in DIRECTIONS for d in pattern):
            raise ValueError('Patrón incompatible con N o con SUBE/BAJA')
    count_paths = 2 ** (config.steps - 1) if config.paths is None else len(config.paths)
    count = count_paths * len(config.patterns)
    if count == 0:
        raise ValueError('Debe seleccionarse al menos un camino')
    if (count > 8 or count * config.steps > 24) and not allow_large:
        raise ValueError(f'Alcance: {count} escenarios, {count * config.steps} ciclos; '
                         'requiere autorización explícita y allow_large=True')
    paths = (tuple(product(DIRECTIONS, repeat=config.steps - 1))
             if config.paths is None else tuple(tuple(p) for p in config.paths))
    for path in paths:
        if len(path) != config.steps - 1 or any(d not in DIRECTIONS for d in path):
            raise ValueError('Cada camino debe contener M-1 movimientos SUBE/BAJA')
    result = []
    for pattern in config.patterns:
        for path in paths:
            bids = [config.initial_bid]
            for d in path:
                bids.append(bids[-1] + (config.R if d == 'SUBE' else -config.R))
            if min(bids) <= 0:
                raise ValueError('El camino contiene un BID no positivo')
            result.append(Scenario(f'E{len(result)+1:02}', tuple(path), tuple(pattern), tuple(bids)))
    return result


def _dependencies():
    from back_test.backtest import BackTest
    from back_test.serie_velas_simple import SerieVelasSimple
    from mcpa.controlador import ControladorMPC
    from predict_ia import PredictorFijo
    return BackTest, SerieVelasSimple, ControladorMPC, PredictorFijo


def _components(config, scenario, retained):
    BackTest, Serie, Controller, Fixed = _dependencies()
    factories = (config.strategy_factory, config.success_factory, config.failure_factory)
    components = [f() if f is not None else None for f in factories]
    predictor = (config.predictor_factory or Fixed)(scenario.pattern, config.R, config.spread)
    for obj in [*components, predictor]:
        if obj is not None:
            if any(obj is previous for previous in retained):
                raise ValueError('La factoría reutilizó una instancia mutable entre componentes/escenarios')
            retained.append(obj)
    strategy, success, failure = components
    if strategy is None:
        raise ValueError('La factoría de estrategia no puede devolver None')
    prefix = [1 if i % 2 == 0 else 0 for i in range(config.history)]
    initial = config.initial_bid - config.R * sum(1 if m else -1 for m in prefix)
    moves = prefix + [1 if d == 'SUBE' else 0 for d in scenario.path] + [1] * config.horizon
    bid = initial
    for move in [None, *moves]:
        if move is not None:
            bid += config.R if move else -config.R
        if bid <= 0:
            raise ValueError('El histórico o las velas auxiliares contienen BID no positivo')
    series = Serie(p0=initial, secuencia=moves, spread=config.spread, step=config.R,
                   t0=config.t0, intervalo=config.interval_minutes)
    controller = Controller(predictor, success, failure, config.horizon, config.spread,
                            strategy, pip_size=config.pip_size, lots_max=config.lots_max,
                            solver_name=config.solver_name, debug=False)
    return BackTest(series, controller, n_historico=config.history, debug=False), controller


def _status(e):
    if e is None:
        return 'NO_EJECUTADO'
    if e.error is not None or e.fase == 'error':
        return 'ERROR_' + (e.motivo or e.fase)
    return {0: 'OPTIMO', 1: 'FACTIBLE_NO_OPTIMO', 2: 'INFACTIBLE', 3: 'NO_ACOTADO',
            4: 'ANORMAL', 5: 'MODELO_INVALIDO', 6: 'NO_RESUELTO'}.get(e.status_solver, 'SIN_SOLUCION')


def _inventory(positions):
    return [(p.ticket, type(p).__name__, p.open, p.lots_open) for p in positions]


def _reconcile(case, config):
    """Observaciones de contratos; nunca modifica estados ni decisiones."""
    previous = None
    for i, e in enumerate(case.states):
        if e is None:
            continue
        prefix = f'{case.scenario.id}-I{i:02}'
        def check(ok, text):
            if not ok:
                case.incidents.append(f'{prefix}: {text}')
        def near(a, b, tol=1e-6):
            return a is not None and b is not None and abs(float(a)-float(b)) <= tol
        check(e.indice_logico == i and e.instante == config.history+i, 'índices inesperados')
        check(e.precio_actual.bid == case.scenario.bids[i], 'BID real inesperado')
        check(e.precio_actual.ask == e.precio_actual.bid + config.spread, 'ASK/spread inesperado')
        if previous is not None:
            check(near(e.bn_acumulado_antes, previous.bn_acumulado_despues), 'discontinuidad de BN')
            check(_inventory(e.posiciones_abiertas) == _inventory(previous.posiciones_despues),
                  'discontinuidad de tickets/volúmenes')
        for phase in ('antes', 'despues'):
            pl, eq, bn = (getattr(e, f'pl_{phase}_operar'), getattr(e, f'eq_{phase}_operar'),
                          getattr(e, f'bn_acumulado_{phase}'))
            if all(x is not None for x in (pl, eq, bn)):
                check(near(eq, float(bn)+float(pl)), f'EQ != BN+PL ({phase})')
                positions = e.posiciones_abiertas if phase == 'antes' else e.posiciones_despues
                # Comprobación independiente de revaloración, sin ejecutar Market.
                from market import Buy
                manual = sum((p.lots_open * ((e.precio_actual.bid-p.open) if isinstance(p, Buy)
                              else (p.open-e.precio_actual.ask)) / config.pip_size
                              for p in positions), D(0))
                check(near(pl, manual), f'PL no corresponde al precio observado ({phase})')
        if e.fase == 'ejecutado' and e.resultado is not None:
            r = e.resultado
            # El DTO público redondea a centésimas; la identidad contable no.
            check(near(e.pl_despues_operar, r.pl0, .005001), 'PL k=0 difiere del solver')
            check(near(e.eq_despues_operar, r.eq0, .005001), 'EQ k=0 difiere del solver')
            delta = float(e.bn_acumulado_despues)-float(e.bn_acumulado_antes)
            check(near(delta, r.bn0, .005001), 'BN realizado k=0 difiere del solver')
            expected_open = [(p.tipo, p.precio_apertura, p.lotes_apertura)
                             for p in r.posiciones if p.instante_apertura == 0]
            actual_open = [(o.tipo, o.precio, float(o.lotes)) for o in e.operaciones if o.accion == 'abrir']
            check(len(expected_open) == len(actual_open) and all(
                a[:2] == b[:2] and near(a[2], b[2]) for a, b in zip(expected_open, actual_open)),
                'aperturas ejecutadas difieren de k=0')
            old_tickets = iter(sorted(p.ticket for p in e.posiciones_abiertas))
            expected_close = []
            for p in r.posiciones:
                if p.instante_apertura == -1:
                    ticket = next(old_tickets, None)
                    expected_close.extend((ticket, c.lotes) for c in p.cierres if c.instante == 0)
            actual_close = [(o.ticket, float(o.lotes)) for o in e.operaciones if o.accion == 'cerrar']
            check(len(expected_close) == len(actual_close) and all(
                a[0] == b[0] and near(a[1], b[1]) for a, b in zip(expected_close, actual_close)),
                'cierres ejecutados difieren de k=0')
        previous = e


def _execute(config, scenario, retained):
    case = CaseResult(scenario, [None] * config.steps, ['NO_EJECUTADO'] * config.steps)
    output = StringIO()
    try:
        case.backtest, case.controller = _components(config, scenario, retained)
        with redirect_stdout(output):
            case.backtest.ejecutar()
    except Exception as exc:
        case.incidents.append(f'{scenario.id}: {type(exc).__name__}: {exc}')
    finally:
        case.console = output.getvalue()
        if case.controller is not None:
            attempts = case.controller.intentos
            if len(attempts) > config.steps:
                case.incidents.append(f'{scenario.id}: intentos adicionales inesperados: {len(attempts)}')
            for i, e in enumerate(attempts[:config.steps]):
                case.states[i] = e
                case.statuses[i] = _status(e)
                if e.fase != 'ejecutado':
                    case.incidents.append(f'{scenario.id}-I{i:02}: {case.statuses[i]}; {e.motivo}; {e.error}')
            if len(attempts) < config.steps:
                case.incidents.append(f'{scenario.id}: {config.steps-len(attempts)} ciclos pendientes/no ejecutados')
        _reconcile(case, config)
    return case


def _magnitudes(e):
    if e is None:
        return 'Sin valoración disponible; ciclo no ejecutado.'
    def fmt(x):
        return '-' if x is None else f'{float(x):.2f}'
    before = '/'.join(fmt(x) for x in (e.pl_antes_operar, e.bn_acumulado_antes, e.eq_antes_operar))
    after = '/'.join(fmt(x) for x in (e.pl_despues_operar, e.bn_acumulado_despues, e.eq_despues_operar))
    return f'PL/BN acumulado/EQ antes: {before}; después: {after}. Fase: {e.fase}.'


def _draw_blocks(cases, config, folder):
    import matplotlib.pyplot as plt
    from drawing.forex_drawing import ForexDrawing
    from drawing.equity_drawing import EquityDrawing
    from PIL import Image
    blocks = []
    for case in cases:
        s = case.scenario
        description = (f'{s.id}: {" → ".join(s.path) or "un precio"}; '
                       f'BID {", ".join(map(str, s.bids))}; patrón {"/".join(s.pattern)}')
        for i in range(config.steps + 1):
            market = i == config.steps
            identifier = f'{s.id}-MERCADO' if market else f'{s.id}-I{i:02}'
            e = None if market else case.states[i]
            heading = description + '\n' + identifier
            if not market:
                heading += f' · BID {s.bids[i]} · {case.statuses[i]}'
                if e is not None:
                    heading += f' · rama anterior {e.rama_anterior_observada or "-"}'
            caption = ('Market después de operar; los avisos identifican ciclos sin ejecución completa.'
                       if market else _magnitudes(e))
            if not market and e is not None:
                operations = '; '.join(f'{o.accion} #{o.ticket} {o.tipo} {o.lotes} lotes'
                                       for o in e.operaciones)
                caption += ' ' + (operations or ('Sin operaciones.' if e.fase == 'ejecutado'
                                                else 'Sin operaciones confirmadas.'))
                if e.motivo or e.error:
                    caption += f' {e.motivo or ""} {e.error or ""}'
            warnings = [x for x in case.incidents if x.startswith(identifier + ':')]
            if warnings:
                caption += ' AVISO: ' + '; '.join(warnings)
            if market and case.incidents:
                caption += ' AVISOS: ' + '; '.join(case.incidents)
            block = Block(identifier, heading, caption)
            blocks.append(block)
            if not market and (e is None or e.problema is None or e.resultado is None):
                block.caption += ' Sin solución dibujable.'
                continue
            path = folder / f'{identifier}.png'
            previous_figures = set(plt.get_fignums())
            try:
                with plt.ioff():
                    if market:
                        EquityDrawing().draw_evolucion(case.states, mostrar=False, guardar_en=str(path),
                                                       indices=list(range(config.steps)))
                    else:
                        ForexDrawing().draw(e.problema, e.resultado, titulo=identifier + ' · k relativo',
                                            mostrar=False, guardar_en=str(path))
                with Image.open(path) as im:
                    im.verify()
                    block.size = im.size
                block.image = path
                block.digest = sha256(path.read_bytes()).hexdigest()
            except Exception as exc:
                message = f'{identifier}: ERROR_DIBUJO {type(exc).__name__}: {exc}'
                case.incidents.append(message)
                block.caption += ' ' + message
            finally:
                for number in set(plt.get_fignums()) - previous_figures:
                    plt.close(number)
    return blocks


def _write_document(path, blocks, header):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Mm, Pt
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Mm(420), Mm(297)
    section.top_margin, section.bottom_margin = Mm(28), Mm(12)
    section.header_distance = Mm(4)
    section.left_margin = section.right_margin = Mm(14)
    style = doc.styles['Normal']
    style.font.name, style.font.size = 'Arial', Pt(10)
    style.paragraph_format.space_after = Pt(3)
    section.header.paragraphs[0].text = header
    for run in section.header.paragraphs[0].runs:
        run.font.name, run.font.size = 'Arial', Pt(8)
    for i, block in enumerate(blocks):
        if i:
            doc.add_page_break()
        doc.add_paragraph(block.heading, 'Heading 2')
        if block.image is not None:
            w, h = block.size
            scale = min(390 / w, 205 / h)
            doc.add_picture(str(block.image), width=Mm(w * scale), height=Mm(h * scale))
        doc.add_paragraph(block.caption)
    with path.open('xb') as stream:
        doc.save(stream)


def _verify_document(path, blocks):
    from docx import Document
    from PIL import Image
    from io import BytesIO
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('DOCX corrupto')
        if any('TargetMode="External"' in archive.read(n).decode('utf-8')
               for n in archive.namelist() if n.endswith('.rels')):
            raise ValueError('El documento contiene relaciones externas')
    doc = Document(path)
    headings = [p.text for p in doc.paragraphs if p.style.name == 'Heading 2']
    if headings != [b.heading for b in blocks] or doc.tables:
        raise ValueError('Orden/cobertura de bloques incorrecto o tablas inesperadas')
    expected = [b for b in blocks if b.image is not None]
    if len(doc.inline_shapes) != len(expected):
        raise ValueError('Recuento de imágenes incorrecto')
    for shape, block in zip(doc.inline_shapes, expected):
        rid = shape._inline.graphic.graphicData.pic.blipFill.blip.embed
        part = doc.part.related_parts[rid]
        if sha256(part.blob).hexdigest() != block.digest:
            raise ValueError(f'Imagen incorrecta: {block.id}')
        with Image.open(BytesIO(part.blob)) as im:
            im.verify()
            if im.size != block.size:
                raise ValueError('Dimensiones de imagen incorrectas')
        if abs(shape.width/shape.height - block.size[0]/block.size[1]) > 1e-5:
            raise ValueError('Imagen deformada')
    if len(doc.element.xpath('//w:br[@w:type="page"]')) != len(blocks)-1:
        raise ValueError('Separación de páginas incorrecta')


def _cleanup(folder, blocks):
    if folder.is_symlink():
        raise ValueError('Directorio temporal ajeno: enlace simbólico')
    folder = folder.resolve(strict=True)
    allowed = {folder / f'{b.id}.png' for b in blocks}
    actual = set(folder.iterdir())
    if any(p.is_symlink() or p.resolve().parent != folder or not p.is_file()
           for p in actual) or not actual <= allowed:
        raise ValueError('Temporal ajeno o ruta insegura; se conserva la evidencia')
    for path in actual:
        path.unlink()
    folder.rmdir()


def _open_word(path):
    """Reutiliza la apertura de Word ya existente, sin ejecutar su campaña."""
    name = '_backtest_existing_word_opener'
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(
            name, ROOT / 'experiments/001-differences_solver/evaluate_differences_strategy.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module._open_word(path)


def _provenance(config):
    provenance = {'python': sys.version, 'config': repr(config), 'git_commit': None, 'git_status': None}
    for key, args in [('git_commit', ['rev-parse', 'HEAD']), ('git_status', ['status', '--short'])]:
        result = subprocess.run(['git', '-c', f'safe.directory={ROOT.as_posix()}', *args],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        provenance[key] = result.stdout.strip() if result.returncode == 0 else result.stderr.strip()
    files = ['src/back_test/backtest.py', 'src/mcpa/controlador.py', 'src/lp_model/differences_solver.py',
             'src/lp_model/differences_solver_estrategias.py', 'src/mcpa/trayectoria_fallo.py',
             'src/drawing/equity_drawing.py', 'experiments/002-backtest/evaluate_backtest.py']
    provenance['sha256'] = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in files}
    import ortools
    provenance['ortools'] = ortools.__version__
    return provenance


def evaluate_backtest(config: Config, *, results_dir: Path = DEFAULT_RESULTS,
                      open_word: bool = True, allow_large: bool = False) -> EvaluationResult:
    selected = scenarios(config, allow_large=allow_large)
    print(f'Campaña: {len(selected)} escenarios; {len(selected)*config.steps} ciclos previstos.', flush=True)
    provenance = _provenance(config)
    cases, retained = [], []
    for scenario in selected:
        print(f'{scenario.id}: ejecutando BackTest real...', flush=True)
        case = _execute(config, scenario, retained)
        cases.append(case)
        print(f'{scenario.id}: {dict(Counter(case.statuses))}; incidencias={len(case.incidents)}', flush=True)
    run = Path(results_dir).resolve() / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid4().hex[:12])
    run.mkdir(parents=True, exist_ok=False)
    folder = run / '_imagenes_temporales'
    folder.mkdir()
    blocks = _draw_blocks(cases, config, folder)
    effective = next((e.configuracion for c in cases for e in c.states if e is not None), {})
    provenance['effective_components'] = effective
    provenance['scenarios'] = selected
    code_id = sha256(repr(sorted(provenance['sha256'].items())).encode('utf-8')).hexdigest()[:16]
    provenance['code_id'] = code_id
    # Configuración efectiva también visible en Word; los snapshots completos quedan en memoria.
    components_header = {k: v for k, v in effective.items()
                         if k in ('estrategia', 'trayectoria_acierto', 'trayectoria_fallo')}
    header = (f'SPEC-011B · N={config.horizon}, M={config.steps}, H={config.history}, '
              f'BID0={config.initial_bid}, R={config.R}, spread={config.spread}, '
              f'pip={config.pip_size}, lotes≤{config.lots_max}, rejilla=.01, {config.solver_name}. '
              f'{components_header} · código {provenance["git_commit"]}; cambios locales='
              f'{bool(provenance["git_status"])}; huella={code_id}; '
              f'serie sintética {config.t0.isoformat()}, Δt={config.interval_minutes} min.')
    document = run / 'informe.docx'
    _write_document(document, blocks, header)
    _verify_document(document, blocks)
    _cleanup(folder, blocks)
    _verify_document(document, blocks)
    if set(run.iterdir()) != {document}:
        raise ValueError('La carpeta final contiene artefactos inesperados; no se abre Word')
    incidents = [x for c in cases for x in c.incidents]
    result = EvaluationResult(document, len(selected), len(selected)*config.steps, cases, incidents,
                              sum(b.image is not None for b in blocks),
                              not incidents and all(e is not None for c in cases for e in c.states),
                              Opening(open_word), provenance)
    if open_word:
        result.opening = _open_word(document)
    print(f'Completada={result.complete}; escenarios intentados={result.attempted_scenarios}/'
          f'{result.expected_scenarios}; intentos={result.attempted_cycles}/{result.expected_cycles}; '
          f'estados={result.statuses}; incidencias={len(incidents)}; figuras={result.figures}.', flush=True)
    for incident in incidents:
        print(incident, flush=True)
    print(f'Word: {document}\nApertura: {result.opening}', flush=True)
    return result


def reference_config():
    from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
    from mcpa.trayectoria_fallo import TrayectoriaFalloPropuesta
    return Config(strategy_factory=lambda: EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA),
                  failure_factory=TrayectoriaFalloPropuesta)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open-word', action='store_true')
    parser.add_argument('--results-dir', type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args(argv)
    result = evaluate_backtest(reference_config(), results_dir=args.results_dir,
                               open_word=not args.no_open_word)
    return 0 if result.complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
