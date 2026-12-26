"""SPEC-012E: una campaña, tres Strategies y un Word, sin efectos al importar.

Desde la raíz (PowerShell):
    $env:PYTHONPATH="$PWD/src"; $env:MPLBACKEND='Agg'
    & ./env311/Scripts/python.exe -B experiments/002-backtest/evaluate_backtest_tracking.py

--no-open-word desactiva apertura; --results-dir selecciona el directorio padre.
API: evaluate_tracking(selecciones, results_dir=..., open_word=False, allow_large=False).
Cada Selection recibe Config de 011B y una policy o factoría. Componentes mutables
compartidos se rechazan; usar factorías para varios escenarios. paths=None sólo
enumera campañas cortas. El CLI autoriza únicamente el catálogo aprobado 22/124.
Las utilidades internas de Word de 011B se encapsulan aquí sin modificarlo.
"""
from __future__ import annotations

from collections import Counter
from contextlib import redirect_stdout
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
import importlib.util
from io import StringIO
from pathlib import Path
import re
import sys
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS = ROOT / 'experiments/002-backtest/resultados/tracking'


def legacy():
    name = '_tracking_012e_legacy'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name('evaluate_backtest.py'))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


@dataclass(frozen=True)
class Selection:
    id: str
    description: str
    config: Any
    policy: Any
    lots_grid: D = D('.01')


@dataclass
class CaseResult:
    selection: Selection
    scenario: Any
    records: list = field(default_factory=list)
    incidents: list[str] = field(default_factory=list)
    controller: Any = None
    backtest: Any = None
    console: str = ''

    @property
    def counts(self):
        from tracking.contracts import Event
        c, records = self.controller, [r for r in self.records if r is not None]
        failures_above, terminal_below = 0, 0
        for r in records:
            component = dict(r.configuracion).get('policy')
            u = None if component is None else dict(component[1]).get('U')
            # Sólo describir hechos capturados; no habilita operaciones ni clasifica.
            if u is not None and r.ciclo_antes is not None:
                failures_above += int(r.observacion.evento == Event.FAILURE
                    and r.antes.eq_real is not None
                    and r.antes.eq_real >= r.ciclo_antes.eq_referencia + u)
                terminal_below += int(r.observacion.evento == Event.SUCCESS
                    and r.plan_antes is not None
                    and r.observacion.k == r.plan_antes.vista.horizonte
                    and r.comprobacion_umbral is not None
                    and r.comprobacion_umbral.delta_observado < u)
        return dict(observations=len(records), cycles=len(c.ciclos) if c else 0,
                    plans=len(c.planes) if c else 0,
                    successes=sum(r.rama_anterior_observada == 'a' for r in records),
                    failures=sum(r.rama_anterior_observada == 'f' for r in records),
                    errors=sum(r.observacion.evento == Event.ERROR for r in records),
                    liquidations=sum(any(p.fase == 'liquidado' for p in r.fases) for r in records),
                    open_cycles=sum(cycle.estado == 'activo' for cycle in c.ciclos) if c else 0,
                    failure_above_target=failures_above, terminal_below_target=terminal_below,
                    incidents=len(self.incidents))


@dataclass
class EvaluationResult:
    document: Path
    cases: list[CaseResult]
    complete: bool
    figures: int
    opening: Any
    provenance: dict

    @property
    def incidents(self):
        return [i for c in self.cases for i in c.incidents]

    @property
    def counts(self):
        result = Counter()
        for case in self.cases:
            result.update(case.counts)
        return dict(scenarios=len(self.cases), expected_observations=sum(
            c.selection.config.steps for c in self.cases), **result)


def select(selections, *, allow_large=False):
    selected, ids = [], set()
    for selection in selections:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', selection.id):
            raise ValueError('ID de escenario inseguro o vacío.')
        if selection.lots_grid != D('.01'):
            raise ValueError('El modelo vigente exige rejilla .01.')
        for s in legacy().scenarios(selection.config, allow_large=allow_large):
            identifier = selection.id
            # Un ID base puede describir una enumeración corta explícitamente.
            if len(selection.config.patterns) * (len(selection.config.paths)
                    if selection.config.paths is not None else 2 ** (selection.config.steps-1)) > 1:
                identifier += '-' + s.id
            if identifier in ids:
                raise ValueError('IDs de escenario duplicados.')
            ids.add(identifier)
            selected.append((selection, replace(s, id=identifier)))
    observations = sum(s.config.steps for s, _ in selected)
    if not selected or ((len(selected) > 8 or observations > 24) and not allow_large):
        raise ValueError(f'Alcance {len(selected)} escenarios/{observations} observaciones requiere allow_large=True.')
    return selected


def reference_catalog():
    from tracking.receding_horizon_tracking import RecedingHorizonTracking
    from tracking.success_path_tracking import SuccessPathTracking
    from tracking.profit_target_tracking import ProfitTargetTracking
    base = legacy().reference_config()
    result = []
    for direction in ('SUBE', 'BAJA'):
        for path in (('SUBE', 'SUBE'), ('SUBE', 'BAJA'), ('BAJA', 'SUBE'), ('BAJA', 'BAJA')):
            result.append(Selection(f'R{len(result)+1:02}', 'MPC clásico · referencia 011B',
                replace(base, patterns=((direction,)*5,), paths=(path,)), RecedingHorizonTracking))
    for direction in ('SUBE', 'BAJA'):
        for events in ('FAAF', 'AAAAAA', 'AAAAFA'):
            path = tuple(direction if e == 'A' else ('BAJA' if direction == 'SUBE' else 'SUBE') for e in events)
            result.append(Selection(f'S{sum(s.id.startswith("S") for s in result)+1:02}',
                'SuccessPath · ' + events, replace(base, patterns=((direction,)*5,),
                paths=(path,), steps=len(path)+1), SuccessPathTracking))
    for direction in ('SUBE', 'BAJA'):
        for u, events in ((D('.88'), 'AAAAAA'), (D('.88'), 'FAAAAAA'),
                          (D('4.00'), 'AAAAAA'), (D('4.00'), 'FFFAAAAA')):
            path = tuple(direction if e == 'A' else ('BAJA' if direction == 'SUBE' else 'SUBE') for e in events)
            result.append(Selection(f'P{sum(s.id.startswith("P") for s in result)+1:02}',
                f'ProfitTarget · U={u} · {events}', replace(base, patterns=((direction,)*5,),
                paths=(path,), steps=len(path)+1), lambda u=u: ProfitTargetTracking(u)))
    return tuple(result)


def _fresh(value, retained):
    obj = value() if callable(value) else value
    if obj is not None:
        if any(obj is previous for previous in retained):
            raise ValueError('Componente reutilizado entre escenarios; se requiere factoría independiente.')
        retained.append(obj)
    return obj


def _components(selection, scenario, retained):
    from back_test.backtest_tracking import BackTestTracking
    from back_test.serie_velas_simple import SerieVelasSimple
    from mcpa.controlador_tracking import ControladorMPCTracking
    from predict_ia import PredictorFijo
    config = selection.config
    strategy, success, failure, policy = [_fresh(v, retained) for v in (
        config.strategy_factory, config.success_factory, config.failure_factory, selection.policy)]
    predictor = (config.predictor_factory or PredictorFijo)(scenario.pattern, config.R, config.spread)
    _fresh(predictor, retained)
    prefix = [1 if i % 2 == 0 else 0 for i in range(config.history)]
    initial = config.initial_bid - config.R * sum(1 if m else -1 for m in prefix)
    moves = prefix + [int(d == 'SUBE') for d in scenario.path] + [1]*config.horizon
    bid = initial
    for m in [None, *moves]:
        if m is not None:
            bid += config.R if m else -config.R
        if bid <= 0:
            raise ValueError('Histórico o velas auxiliares con BID no positivo.')
    series = SerieVelasSimple(initial, moves, config.spread, config.R, config.t0, config.interval_minutes)
    controller = ControladorMPCTracking(predictor, success, failure, config.horizon,
        config.spread, strategy, policy, config.pip_size, config.lots_max, config.solver_name)
    return BackTestTracking(series, controller, config.history), controller


def _execute(selection, scenario, retained):
    case = CaseResult(selection, scenario)
    output = StringIO()
    try:
        with redirect_stdout(output):
            case.backtest, case.controller = _components(selection, scenario, retained)
            case.backtest.ejecutar()
    except Exception as exc:
        case.incidents.append(f'{scenario.id}: {type(exc).__name__}: {exc}')
    finally:
        case.console = output.getvalue()
    actual = list(case.controller.registros) if case.controller else []
    case.records = actual + [None] * (selection.config.steps-len(actual))
    if len(actual) != selection.config.steps:
        case.incidents.append(f'{scenario.id}: observaciones {len(actual)}/{selection.config.steps}.')
    for i, r in enumerate(actual):
        identifier = f'{scenario.id}-I{i:02}'
        if r.error:
            case.incidents.append(f'{identifier}: {r.error}; plan={_id(r.plan_despues)}.')
        if (r.indice_logico != i or r.i != selection.config.history+i or r.precio is None
                or r.precio.bid != scenario.bids[i]):
            case.incidents.append(f'{identifier}: discrepancia de índices o precio real.')
    if case.controller:
        for p in case.controller.planes:
            if p.status_solver != 0 or p.resultado is None:
                case.incidents.append(f'{scenario.id}: plan {p.vista.id} no óptimo, status={p.status_solver}.')
    return case


def _id(obj):
    if obj is None:
        return '-'
    return (obj.vista.id if hasattr(obj, 'vista') else obj.id).rsplit(':', 1)[-1]


def _values(snapshot):
    m = snapshot.magnitudes
    return 'sin valoración' if m is None else f'PL={m.pl:.4f}, BN={snapshot.bn_acumulado}, EQ={snapshot.eq_real}'


def _caption(r):
    if r is None:
        return 'NO EJECUTADO; sin datos ni figura inventados.'
    d, obs = r.decision, r.observacion
    text = (f'{obs.evento.value}, k observado={obs.k}; '
            f'rama anterior observada={r.rama_anterior_observada or "-"}; '
            f'{d.accion.value if d else "sin decisión"}: {d.motivo if d else r.error}. '
            f'Antes: {_values(r.antes)}. Después: {_values(r.despues)}. ')
    text += '; '.join(f'{o.accion} #{o.ticket} {o.tipo} {o.lotes} @ {o.precio}' for o in r.operaciones)
    if not r.operaciones:
        text += 'Sin operaciones confirmadas.' if r.error else 'Sin operaciones comprobadas.'
    if r.comprobacion_umbral:
        t = r.comprobacion_umbral
        text += f' U comprobado: ΔEQ={t.delta_observado}, U={t.U}, objetivo={t.objetivo_absoluto}.'
    if r.ciclo_despues and (r.ciclo_antes is None or r.ciclo_antes.id != r.ciclo_despues.id):
        phases = [p for p in r.fases if p.fase in ('liquidado', 'referencia_ciclo', 'ejecutado')]
        text += ' Fases mismo i: ' + ' → '.join(
            f'{p.fase} {_id(r.ciclo_despues) if p.fase != "liquidado" else _id(r.ciclo_antes)} '
            f'EQ={p.mercado.eq_real}' for p in phases) + '.'
    if r.error:
        text += ' ERROR: ' + r.error
    return text


def _profit(records):
    return any(r is not None and dict(dict(r.configuracion)['policy'][1]).get('U') is not None
               for r in records)


def _draw_blocks(cases, folder):
    import matplotlib.pyplot as plt
    from PIL import Image
    from tracking.captura import dibujar_plan, estado_para_equity
    from drawing.equity_drawing import EquityDrawing
    from drawing.profit_target_drawing import ProfitTargetDrawing
    engine, blocks = legacy(), []
    for case in cases:
        s, config = case.scenario, case.selection.config
        effective = next((dict(r.configuracion) for r in case.records if r is not None), {})
        info = (f'{case.selection.description}; movimientos={s.path}; patrón={s.pattern}; BID={s.bids}. '
                f'N={config.horizon}, M={config.steps}, H={config.history}, R={config.R}, spread={config.spread}, '
                f'q={config.pip_size}, máximo={config.lots_max}, rejilla={case.selection.lots_grid}, {config.solver_name}; '
                f't0={config.t0.isoformat()}, Δt={config.interval_minutes} min. Componentes efectivos: {effective}.')
        blocks.append(engine.Block(s.id+'-CONFIG', s.id+' · '+case.selection.description, info))
        cache = {}
        for i in range(config.steps+1+int(_profit(case.records))):
            market, profit = i == config.steps, i == config.steps+1
            r = case.records[i] if i < config.steps else None
            identifier = s.id + ('-MERCADO' if market else '-OBJETIVO' if profit else f'-I{i:02}')
            heading = identifier
            caption = _caption(r) if not (market or profit) else (
                'PL/EQ/BN reales tras operar; sin cierre final forzado.' if market else
                'EQ previa/posterior, referencia y objetivo por ciclo; U sólo se comprueba en aciertos. '
                'Fases de reinicio en el mismo i. Los segmentos no declaran eventos entre muestras.')
            plan = None if r is None else r.plan_despues
            if r is not None:
                new = plan is not None and plan.vista.origen_i == r.i
                heading += (f' · i={r.i}/{r.indice_logico} · C {_id(r.ciclo_antes)}→{_id(r.ciclo_despues)}'
                            f' · O {_id(r.plan_antes)}→{_id(plan)} · '
                            f'{"nuevo k=0" if new else "nodo seguido k="+str(r.observacion.k)}')
                caption += f' Plan observado {_id(r.plan_antes)}; figura de {_id(plan)}.'
            block = engine.Block(identifier, heading, caption)
            blocks.append(block)
            if not (market or profit) and (r is None or r.error or plan is None
                    or plan.resultado is None or plan.status_solver != 0):
                block.caption += ' Sin solución dibujable de esta decisión.'
                continue
            if not (market or profit) and plan.vista.id in cache:
                block.image, block.digest, block.size = cache[plan.vista.id]
                continue
            path = folder / (identifier+'.png')
            previous = set(plt.get_fignums())
            try:
                with plt.ioff():
                    if market:
                        states = [estado_para_equity(x) if x is not None else None for x in case.records]
                        EquityDrawing().draw_evolucion(states, mostrar=False, guardar_en=str(path),
                                                      indices=list(range(config.steps)))
                    elif profit:
                        ProfitTargetDrawing().draw(case.records, indices=list(range(config.steps)),
                            titulo=s.id+' · '+case.selection.description, mostrar=False, guardar_en=str(path))
                    else:
                        dibujar_plan(plan, titulo=f'{s.id} · O={_id(plan)} · k relativo al plan', guardar_en=str(path))
                with Image.open(path) as im:
                    im.verify()
                    block.size = im.size
                block.image, block.digest = path, sha256(path.read_bytes()).hexdigest()
                if not (market or profit):
                    cache[plan.vista.id] = (block.image, block.digest, block.size)
            except Exception as exc:
                case.incidents.append(f'{identifier}: ERROR_DIBUJO {type(exc).__name__}: {exc}')
                block.caption += ' ' + case.incidents[-1]
            finally:
                for n in set(plt.get_fignums())-previous:
                    plt.close(n)
        blocks.append(engine.Block(s.id+'-RESULTADO', s.id+' · recuentos efectivos',
            f'{case.counts}. ' + ('NO VALIDADA: '+'; '.join(case.incidents) if case.incidents else
            'Sin incidencias. Ciclos activos al terminar se conservan abiertos. '
            'failure_above_target y terminal_below_target cuentan sólo ProfitTarget: '
            'cero significa transición no ejercitada en este escenario real; los fixtures no se suman.')))
    return blocks


def evaluate_tracking(selections, *, results_dir=DEFAULT_RESULTS, open_word=True, allow_large=False):
    selected = select(selections, allow_large=allow_large)
    engine, cases, retained = legacy(), [], []
    provenance = engine._provenance(tuple(s for s, _ in selected))
    for name in ('experiments/002-backtest/evaluate_backtest_tracking.py',
                 'src/drawing/profit_target_drawing.py', 'src/back_test/backtest_tracking.py',
                 'src/mcpa/controlador_tracking.py', *[str(p.relative_to(ROOT)).replace('\\', '/')
                    for p in sorted((ROOT/'src/tracking').glob('*.py'))]):
        provenance['sha256'][name] = sha256((ROOT/name).read_bytes()).hexdigest()
    provenance['code_id'] = sha256(repr(sorted(provenance['sha256'].items())).encode()).hexdigest()[:16]
    print(f'Campaña: {len(selected)} escenarios; {sum(s.config.steps for s, _ in selected)} observaciones.', flush=True)
    for selection, scenario in selected:
        print(f'{scenario.id}: ejecutando tracking real...', flush=True)
        case = _execute(selection, scenario, retained)
        cases.append(case)
        print(f'{scenario.id}: {case.counts}', flush=True)
    run = Path(results_dir).resolve() / (datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:12])
    run.mkdir(parents=True, exist_ok=False)
    folder = run/'_imagenes_temporales'
    folder.mkdir()
    blocks = _draw_blocks(cases, folder)
    complete = not any(c.incidents for c in cases)
    status = 'VALIDADA' if complete else 'NO VALIDADA · DIAGNÓSTICO'
    header = (f'SPEC-012E · {status} · escenarios={len(cases)} · código={provenance["git_commit"]} · '
              f'cambios locales={bool(provenance["git_status"])} · huella={provenance["code_id"]}')
    blocks.insert(0, engine.Block('CAMPANA', 'SPEC-012E · '+status,
        'Catálogo acotado aprobado; datos sintéticos, sin conclusiones financieras. '
        + str({c.scenario.id: c.counts for c in cases})))
    document = run/'informe.docx'
    engine._write_document(document, blocks, header)
    engine._verify_document(document, blocks)
    engine._cleanup(folder, blocks)
    engine._verify_document(document, blocks)
    if set(run.iterdir()) != {document}:
        raise ValueError('Artefactos inesperados; documento no definitivo, no se abre Word.')
    result = EvaluationResult(document, cases, complete, sum(b.image is not None for b in blocks),
                              engine.Opening(open_word), provenance)
    if open_word:
        result.opening = engine._open_word(document)
    print(f'{status}; recuentos={result.counts}; figuras={result.figures}', flush=True)
    for incident in result.incidents:
        print(incident, flush=True)
    print(f'Word: {document}\nApertura: {result.opening}', flush=True)
    return result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open-word', action='store_true')
    parser.add_argument('--results-dir', type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args(argv)
    result = evaluate_tracking(reference_catalog(), results_dir=args.results_dir,
                               open_word=not args.no_open_word, allow_large=True)
    return 0 if result.complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
