"""EXP-BT-01..11: infraestructura y una integración real de tres ciclos N=5."""
from contextlib import ExitStack, redirect_stdout
from dataclasses import replace
from decimal import Decimal as D
import importlib.util
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / 'experiments/002-backtest/evaluate_backtest.py'
spec = importlib.util.spec_from_file_location('backtest_experiments_under_test', ENGINE)
engine = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine
spec.loader.exec_module(engine)


class TestBacktestExperiments(unittest.TestCase):
    def setUp(self):
        self.config = engine.reference_config()
        self.output = StringIO()
        p = patch('sys.stdout', self.output)
        p.start()
        self.addCleanup(p.stop)

    def test_exp_bt_01_reference_order_and_scope(self):
        cases = engine.scenarios(self.config)
        self.assertEqual([s.id for s in cases], [f'E{i:02}' for i in range(1, 9)])
        expected = [('1.25000', '1.25100', '1.25200'), ('1.25000', '1.25100', '1.25000'),
                    ('1.25000', '1.24900', '1.25000'), ('1.25000', '1.24900', '1.24800')]
        self.assertEqual([tuple(map(str, s.bids)) for s in cases], expected * 2)
        self.assertEqual([s.pattern for s in cases], [('SUBE',)*5]*4 + [('BAJA',)*5]*4)
        with self.assertRaisesRegex(ValueError, '32 escenarios, 160 ciclos'):
            engine.scenarios(replace(self.config, steps=5))
        self.assertEqual(len(engine.scenarios(replace(self.config, steps=1))), 2)

    def test_exp_bt_02_effective_components_none_zero_and_parameters(self):
        strategy, zero = object(), SimpleNamespace(calcular=Mock(return_value=[0]*5))
        factory = Mock(return_value=zero)
        config = replace(self.config, strategy_factory=lambda: strategy, failure_factory=factory)
        bt, c = engine._components(config, engine.scenarios(config)[0], [])
        self.assertIs(c._estrategia, strategy)
        self.assertIsNone(c._trayectoria_acierto)
        self.assertIs(c._trayectoria_fallo, zero)
        self.assertEqual(zero.calcular(), [0]*5)
        self.assertEqual(c._predictor._patron, ('SUBE',)*5)
        self.assertEqual((c._spread, c._pip_size, c._lots_max), (D('.00012'), D('.00001'), .1))
        _, absent = engine._components(replace(config, failure_factory=None), engine.scenarios(config)[0], [])
        self.assertIsNone(absent._trayectoria_fallo)
        for change in ({'pip_size': D('.0001')}, {'lots_max': .2}, {'history': 0}):
            with self.assertRaises(ValueError):
                engine.scenarios(replace(config, **change))

    def test_exp_bt_03_components_are_independent_and_singletons_rejected(self):
        retained = []
        a, b = [engine._components(self.config, s, retained) for s in engine.scenarios(self.config)[:2]]
        self.assertIsNot(a[1].market, b[1].market)
        self.assertIsNot(a[1]._estrategia, b[1]._estrategia)
        self.assertIsNot(a[1]._predictor, b[1]._predictor)
        singleton = self.config.strategy_factory()
        bad = replace(self.config, strategy_factory=lambda: singleton)
        retained = []
        engine._components(bad, engine.scenarios(bad)[0], retained)
        with self.assertRaisesRegex(ValueError, 'reutilizó'):
            engine._components(bad, engine.scenarios(bad)[1], retained)

    def test_exp_bt_04_05_real_three_cycles_original_dto_no_resolve_for_drawing(self):
        from lp_model.differences_solver import DifferencesSolver
        from drawing.forex_drawing import ForexDrawing
        from drawing.equity_drawing import EquityDrawing
        from docx import Document
        from test_backtest_three_steps import TestBacktestReal
        solves, drawn, evolution = [], [], []
        original_solve, original_draw = DifferencesSolver.solve, ForexDrawing.draw
        original_evolution = EquityDrawing.draw_evolucion
        def solve(obj, *args, **kwargs):
            result = original_solve(obj, *args, **kwargs)
            solves.append(result)
            return result
        def draw(obj, problem, result, *args, **kwargs):
            drawn.append((problem, result))
            return original_draw(obj, problem, result, *args, **kwargs)
        def draw_evolution(obj, states, *args, **kwargs):
            evolution.append((states, kwargs))
            return original_evolution(obj, states, *args, **kwargs)
        config = replace(self.config, patterns=(('SUBE',)*5,), paths=(('SUBE', 'SUBE'),))
        with TemporaryDirectory() as tmp, \
             patch.object(DifferencesSolver, 'solve', solve), \
             patch.object(ForexDrawing, 'draw', draw), \
             patch.object(EquityDrawing, 'draw_evolucion', draw_evolution), \
             patch('matplotlib.pyplot.show', side_effect=AssertionError('GUI')), \
             patch.object(engine, '_open_word') as opening:
            result = engine.evaluate_backtest(config, results_dir=Path(tmp), open_word=False)
            self.assertTrue(result.complete, result.incidents)
            self.assertEqual((result.attempted_cycles, result.figures), (3, 4))
            self.assertEqual(len(solves), 3)
            for e, (problem, answer) in zip(result.cases[0].states, drawn):
                self.assertIs(e.problema, problem)
                self.assertIs(e.resultado, answer)
                # Reutilización de las comprobaciones independientes de SPEC-011A.
                TestBacktestReal().comprobar_ciclo(e)
            TestBacktestReal().comprobar_escenario(result.cases[0].backtest,
                                                  result.cases[0].controller, (1, 1), 'SUBE')
            self.assertIs(evolution[0][0], result.cases[0].states)
            self.assertEqual(evolution[0][1]['indices'], [0, 1, 2])
            self.assertEqual(len(Document(result.document).inline_shapes), 4)
            self.assertEqual(list(result.document.parent.iterdir()), [result.document])
            opening.assert_not_called()

    def test_exp_bt_06_statuses_fatal_pending_and_next_scenario(self):
        from mcpa.estado import EstadoControlador
        from market import Price
        def e(status, fase='sin_solucion', error=None, motivo=None):
            return EstadoControlador(10, Price(D('1.25'), D('1.25012')), [],
                                     status_solver=status, fase=fase, error=error, motivo=motivo)
        self.assertEqual([engine._status(x) for x in [e(0), e(1), e(2), e(None), None]],
                         ['OPTIMO', 'FACTIBLE_NO_OPTIMO', 'INFACTIBLE', 'SIN_SOLUCION', 'NO_EJECUTADO'])
        failure = e(None, 'error', 'boom', 'Error en resolucion')
        controller = SimpleNamespace(intentos=[failure])
        bt = SimpleNamespace(ejecutar=Mock(side_effect=RuntimeError('boom')))
        with patch.object(engine, '_components', return_value=(bt, controller)), \
             patch.object(engine, '_reconcile'):
            result = engine._execute(self.config, engine.scenarios(self.config)[0], [])
        self.assertEqual(result.states, [failure, None, None])
        self.assertIn('resolucion', result.statuses[0])
        self.assertEqual(result.statuses[1:], ['NO_EJECUTADO']*2)
        self.assertIn('boom', result.incidents[0])
        # Un fallo de un escenario no impide intentar el siguiente.
        next_bt = SimpleNamespace(ejecutar=Mock())
        next_controller = SimpleNamespace(intentos=[])
        with patch.object(engine, '_components', side_effect=[(bt, controller), (next_bt, next_controller)]), \
             patch.object(engine, '_reconcile'):
            cases = [engine._execute(self.config, s, []) for s in engine.scenarios(self.config)[:2]]
        next_bt.ejecutar.assert_called_once()
        self.assertEqual(cases[0].statuses[1:], ['NO_EJECUTADO']*2)

    def test_exp_bt_07_missing_solver_graphs_and_drawing_error_keep_blocks(self):
        from PIL import Image
        from drawing.equity_drawing import EquityDrawing
        from docx import Document
        cases = [engine.CaseResult(s, [None]*3, ['NO_EJECUTADO']*3)
                 for s in engine.scenarios(self.config)]
        def drawing(obj, states, **kwargs):
            Image.new('RGB', (40, 20), 'blue').save(kwargs['guardar_en'])
        with TemporaryDirectory() as tmp, patch.object(EquityDrawing, 'draw_evolucion', drawing):
            folder = Path(tmp)/'png'
            folder.mkdir()
            blocks = engine._draw_blocks(cases, self.config, folder)
            self.assertEqual(len(blocks), 32)
            self.assertEqual(sum(b.image is not None for b in blocks), 8)
            self.assertEqual([b.id for b in blocks[:4]], ['E01-I00', 'E01-I01', 'E01-I02', 'E01-MERCADO'])
            path = Path(tmp)/'test.docx'
            engine._write_document(path, blocks, 'Test de infraestructura; datos ausentes')
            engine._verify_document(path, blocks)
            engine._cleanup(folder, blocks)
            engine._verify_document(path, blocks)
            self.assertEqual(len(Document(path).inline_shapes), 8)
            # La verificación detecta corrupción de la asociación imagen/bloque.
            blocks[3].digest = 'incorrecto'
            with self.assertRaisesRegex(ValueError, 'Imagen incorrecta'):
                engine._verify_document(path, blocks)
        with TemporaryDirectory() as tmp, \
             patch.object(EquityDrawing, 'draw_evolucion', side_effect=ValueError('fallo gráfico')):
            blocks = engine._draw_blocks(cases[:1], self.config, Path(tmp))
            self.assertIsNone(blocks[-1].image)
            self.assertIn('ERROR_DIBUJO', blocks[-1].caption)

    def infrastructure(self, stack, events):
        def execute(config, scenario, retained):
            return engine.CaseResult(scenario, [None]*3, ['NO_EJECUTADO']*3)
        def write(path, blocks, header):
            events.append('write')
            path.write_bytes(b'doble de infraestructura')
        def verify(path, blocks):
            events.append('verify')
        def clean(folder, blocks):
            events.append('clean')
            folder.rmdir()
        def opening(path):
            self.assertEqual(list(path.parent.iterdir()), [path])
            events.append('open')
            return engine.Opening(True, True, 'mock')
        for name, function in [('_execute', execute), ('_draw_blocks', lambda *args: []),
                               ('_write_document', write), ('_verify_document', verify),
                               ('_cleanup', clean), ('_open_word', opening)]:
            stack.enter_context(patch.object(engine, name, side_effect=function))

    def test_exp_bt_09_10_unique_paths_cleanup_then_open_once(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            events = []
            self.infrastructure(stack, events)
            old = Path(tmp)/'anterior.docx'
            old.write_bytes(b'comentarios del usuario')
            a = engine.evaluate_backtest(self.config, results_dir=Path(tmp))
            self.assertEqual(events, ['write', 'verify', 'clean', 'verify', 'open'])
            events.clear()
            b = engine.evaluate_backtest(self.config, results_dir=Path(tmp), open_word=False)
            self.assertEqual(events, ['write', 'verify', 'clean', 'verify'])
            self.assertNotEqual(a.document, b.document)
            self.assertTrue(a.document.exists())
            self.assertEqual(old.read_bytes(), b'comentarios del usuario')
            self.assertFalse(b.opening.requested)
            self.assertIsNot(a.cases[0].states, b.cases[0].states)

    def test_exp_bt_10_verification_or_cleanup_failure_never_opens(self):
        for name in ('_verify_document', '_cleanup'):
            with self.subTest(name=name), TemporaryDirectory() as tmp, ExitStack() as stack:
                events = []
                self.infrastructure(stack, events)
                stack.enter_context(patch.object(engine, name, side_effect=ValueError('fallo')))
                with self.assertRaisesRegex(ValueError, 'fallo'):
                    engine.evaluate_backtest(self.config, results_dir=Path(tmp))
                self.assertNotIn('open', events)

    def test_exp_bt_09_cleanup_rejects_foreign_files(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'no_es_mio.txt'
            path.write_text('conservar')
            with self.assertRaisesRegex(ValueError, 'ajeno'):
                engine._cleanup(Path(tmp), [])
            self.assertEqual(path.read_text(), 'conservar')

    def test_exp_bt_11_import_is_side_effect_free(self):
        code = '''import importlib.util,sys
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('isolated',sys.argv[1])
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
with patch('pathlib.Path.mkdir',side_effect=AssertionError('mkdir')), patch('subprocess.Popen',side_effect=AssertionError('open')):
 spec.loader.exec_module(module)
assert 'matplotlib.pyplot' not in sys.modules
assert 'ortools' not in sys.modules
'''
        result = subprocess.run([sys.executable, '-B', '-c', code, str(ENGINE)],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exp_bt_11_two_real_runs_start_with_clean_market(self):
        config = replace(self.config, horizon=1, steps=1, patterns=(('SUBE',),))
        scenario = engine.scenarios(config)[0]
        a = engine._execute(config, scenario, [])
        b = engine._execute(config, scenario, [])
        self.assertFalse(a.incidents, a.incidents)
        self.assertFalse(b.incidents, b.incidents)
        self.assertIsNot(a.controller.market, b.controller.market)
        self.assertEqual(a.states[0].bn_acumulado_antes, 0)
        self.assertEqual(b.states[0].bn_acumulado_antes, 0)
        self.assertEqual(a.states[0].posiciones_abiertas, [])
        self.assertEqual(b.states[0].posiciones_abiertas, [])
        self.assertEqual(a.states[0].resultado.objetivo, b.states[0].resultado.objetivo)
