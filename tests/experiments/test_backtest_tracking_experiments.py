"""E-T01..08: contratos, DOCX y una integración pequeña real; catálogo real aparte."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT/'experiments/002-backtest/evaluate_backtest_tracking.py'
spec = importlib.util.spec_from_file_location('tracking_experiments_under_test', ENGINE)
engine = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine
spec.loader.exec_module(engine)


class TestTrackingExperiments(unittest.TestCase):
    def setUp(self):
        self.catalog = engine.reference_catalog()
        self.legacy = engine.legacy()
        self.stdout = patch('sys.stdout', StringIO())
        self.stdout.start()
        self.addCleanup(self.stdout.stop)

    def test_e_t01_02_catalogo_aprobado_ids_precios_y_configuracion(self):
        cases = engine.select(self.catalog, allow_large=True)
        self.assertEqual([s.id for _, s in cases],
                         [f'{prefix}{i:02}' for prefix, n in [('R', 8), ('S', 6), ('P', 8)] for i in range(1, n+1)])
        self.assertEqual(sum(s.config.steps for s, _ in cases), 124)
        self.assertEqual([c.config.steps for c in self.catalog[8:14]], [5, 7, 7]*2)
        self.assertEqual([c.config.steps for c in self.catalog[14:]], [7, 8, 7, 9]*2)
        for c, s in cases:
            self.assertEqual(len(s.bids), c.config.steps)
            self.assertEqual(s.bids[0], engine.D('1.25000'))
            self.assertTrue(all(abs(b-a) == engine.D('.00100') for a, b in zip(s.bids, s.bids[1:])))
            policy = c.policy()
            self.assertEqual(hasattr(policy, 'U'), c.id.startswith('P'))
        self.assertEqual([c.policy().U for c in self.catalog[14:]], [engine.D('.88'), engine.D('.88'), engine.D(4), engine.D(4)]*2)
        with self.assertRaises(ValueError):
            engine.select(self.catalog)
        with self.assertRaises(ValueError):
            engine.select([replace(self.catalog[0], id='../ajeno')])
        with self.assertRaises(ValueError):
            engine.select([replace(self.catalog[0], lots_grid=engine.D('.02'))])

    def test_e_t01_02_componentes_instancias_y_aislamiento(self):
        retained = []
        (a, sa), (b, sb) = engine.select(self.catalog[:2])
        ba, ca = engine._components(a, sa, retained)
        bb, cb = engine._components(b, sb, retained)
        self.assertIsNot(ca.market, cb.market)
        self.assertIsNot(ca._planificador.estrategia, cb._planificador.estrategia)
        self.assertIsNone(ca._planificador.generadores[0])
        self.assertEqual(ca._planificador.estrategia.__dict__, a.config.strategy_factory().__dict__)
        singleton = a.policy()
        a = replace(a, policy=singleton)
        engine._components(a, sa, retained)
        with self.assertRaisesRegex(ValueError, 'reutilizado'):
            engine._components(a, sa, retained)

    def test_e_t02_enumeracion_corta_y_duplicados(self):
        c = self.catalog[0]
        expanded = engine.select([replace(c, config=replace(c.config, paths=None))])
        self.assertEqual(len(expanded), 4)
        self.assertEqual([s.id for _, s in expanded], ['R01-E01', 'R01-E02', 'R01-E03', 'R01-E04'])
        with self.assertRaises(ValueError):
            engine.select([c, c])

    def _fixture_selections(self):
        # Sólo dobles de contrato, etiquetados por el propio test y su temporal.
        return [replace(self.catalog[i], config=replace(self.catalog[i].config,
            steps=2, paths=(('SUBE',),))) for i in (0, 8, 14)]

    def test_e_t03_04_07_docx_unico_planes_originales_sin_resolver_al_dibujar(self):
        from tracking_fixtures import proveedor
        from test_success_path_tracking import mantener
        from drawing.forex_drawing import ForexDrawing
        from drawing.profit_target_drawing import ProfitTargetDrawing
        from tracking.contracts import Action
        drawn = []
        original = ForexDrawing.draw
        def draw(obj, problem, result, *args, **kwargs):
            drawn.append((problem, result))
            return original(obj, problem, result, *args, **kwargs)
        with TemporaryDirectory() as tmp, proveedor([mantener]*4) as calls, \
             patch.object(ForexDrawing, 'draw', draw), \
             patch.object(ProfitTargetDrawing, 'draw', autospec=True, side_effect=_PROFIT_DRAW) as profit, \
             patch.object(self.legacy, '_open_word') as opening:
            result = engine.evaluate_tracking(self._fixture_selections(), results_dir=Path(tmp), open_word=False)
            self.assertTrue(result.complete, result.incidents)
            self.assertEqual((len(calls), len(drawn), profit.call_count), (4, 4, 1))
            self.assertEqual(result.counts['observations'], 6)
            self.assertEqual(result.counts['plans'], 4)
            self.assertEqual(result.counts['cycles'], 4)
            self.assertEqual(result.cases[1].records[1].decision.accion, Action.EXECUTE_NODE)
            for case in result.cases:
                for plan in case.controller.planes:
                    self.assertTrue(any(p is plan.problema and a is plan.resultado for p, a in drawn))
            self.assertEqual(result.figures, 10)
            self.assertEqual(list(result.document.parent.iterdir()), [result.document])
            self.assertEqual(list(Path(tmp).rglob('*.docx')), [result.document])
            doc = Document(result.document)
            text = '\n'.join(p.text for p in doc.paragraphs)
            self.assertIn('nodo seguido k=1', text)
            self.assertIn('nuevo k=0', text)
            self.assertIn('rama anterior observada=a', text)
            self.assertEqual(result.counts['failure_above_target'], 0)
            self.assertEqual(result.counts['terminal_below_target'], 0)
            self.assertEqual(sum('OBJETIVO' in p.text for p in doc.paragraphs if p.style.name == 'Heading 2'), 1)
            self.assertEqual(len(doc.inline_shapes), 10)
            opening.assert_not_called()

    def test_e_t06_infactible_y_fuera_del_arbol_diagnosticos(self):
        from tracking_fixtures import proveedor
        from test_success_path_tracking import mantener
        for label, factory, answers, status in (
                ('infactible', None, [None], 2),
                ('no clasificable', lambda pattern, R, spread: FueraArbol(pattern, R, spread), [mantener], 0)):
            selection = replace(self.catalog[8], config=replace(self.catalog[8].config,
                steps=3, paths=(('SUBE', 'SUBE'),), predictor_factory=factory))
            with self.subTest(label=label), TemporaryDirectory() as tmp, proveedor(answers, status=status):
                result = engine.evaluate_tracking([selection], results_dir=Path(tmp), open_word=False)
                self.assertFalse(result.complete)
                self.assertTrue(result.incidents)
                self.assertIsNone(result.cases[0].records[-1])
                text = '\n'.join(p.text for p in Document(result.document).paragraphs)
                self.assertIn('NO VALIDADA', text)
                self.assertIn('NO EJECUTADO', text)

    def test_e_t07_apertura_una_vez_despues_de_verificar_y_limpiar_y_rutas_unicas(self):
        from tracking_fixtures import proveedor
        from test_success_path_tracking import mantener
        order = []
        verify, clean = self.legacy._verify_document, self.legacy._cleanup
        def verified(*a):
            verify(*a)
            order.append('verify')
        def cleaned(*a):
            clean(*a)
            order.append('clean')
        def opened(path):
            self.assertEqual(list(path.parent.iterdir()), [path])
            order.append('open')
            return self.legacy.Opening(True, True, 'mock')
        with TemporaryDirectory() as tmp, proveedor([mantener]*6), \
             patch.object(self.legacy, '_verify_document', verified), \
             patch.object(self.legacy, '_cleanup', cleaned), \
             patch.object(self.legacy, '_open_word', opened):
            paths = [engine.evaluate_tracking([self.catalog[0]], results_dir=Path(tmp), open_word=True).document
                     for _ in range(2)]
            self.assertNotEqual(*paths)
            self.assertEqual(order, ['verify', 'clean', 'verify', 'open']*2)

    def test_e_t07_fallo_verificacion_conserva_evidencia_y_no_abre(self):
        from tracking_fixtures import proveedor
        from test_success_path_tracking import mantener
        with TemporaryDirectory() as tmp, proveedor([mantener]*3), \
             patch.object(self.legacy, '_verify_document', side_effect=ValueError('fixture corrupto')), \
             patch.object(self.legacy, '_open_word') as opening:
            with self.assertRaisesRegex(ValueError, 'corrupto'):
                engine.evaluate_tracking([self.catalog[0]], results_dir=Path(tmp))
            self.assertTrue(list(Path(tmp).rglob('*.png')))
            opening.assert_not_called()

    def test_e_t01_importacion_sin_efectos_laterales(self):
        source = ("import importlib.util,sys,pathlib; p=pathlib.Path(sys.argv[1]); "
                  "s=importlib.util.spec_from_file_location('import_only',p); "
                  "m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m); "
                  "assert 'ortools' not in sys.modules and 'matplotlib' not in sys.modules; "
                  "assert not list(pathlib.Path.cwd().iterdir())")
        with TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, '-B', '-c', source, str(ENGINE)], cwd=tmp, check=True)


from drawing.profit_target_drawing import ProfitTargetDrawing
_PROFIT_DRAW = ProfitTargetDrawing.draw


class FueraArbol:
    def __init__(self, pattern, R, spread):
        self.R, self.spread = R, spread

    def predecir(self, historial, precio_actual, n_horizonte):
        from market.price import Price
        return [Price(precio_actual.bid+(i+1)*self.R*2,
                      precio_actual.bid+(i+1)*self.R*2+self.spread) for i in range(n_horizonte)]


class TestTrackingExperimentsReal(unittest.TestCase):
    def test_e_t08_integracion_tres_modos_reales_y_dibujo_no_resuelve(self):
        from lp_model.differences_solver import DifferencesSolver
        original, calls = DifferencesSolver.solve, []
        def solve(obj, *args, **kwargs):
            value = original(obj, *args, **kwargs)
            calls.append(value)
            return value
        catalog = engine.reference_catalog()
        selected = [replace(catalog[i], config=replace(catalog[i].config,
                    steps=2, paths=(('SUBE',),))) for i in (0, 8, 14)]
        with TemporaryDirectory() as tmp, patch.object(DifferencesSolver, 'solve', solve), \
             redirect_stdout(StringIO()), patch.object(engine.legacy(), '_open_word') as opening:
            result = engine.evaluate_tracking(selected, results_dir=Path(tmp), open_word=False)
            self.assertTrue(result.complete, result.incidents)
            self.assertEqual(result.counts['observations'], 6)
            self.assertEqual(len(calls), result.counts['plans'])
            self.assertEqual(result.counts['plans'], 5)
            self.assertEqual(result.counts['liquidations'], 1)
            self.assertEqual(len({id(c.controller.market) for c in result.cases}), 3)
            self.assertEqual(result.cases[2].records[1].ciclo_despues.origen_logico, 1)
            opening.assert_not_called()


if __name__ == '__main__':
    unittest.main()
