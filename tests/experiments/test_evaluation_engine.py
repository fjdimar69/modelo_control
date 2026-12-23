"""EV-01..EV-15 de SPEC-010; sin Word visible ni informes persistentes."""

from contextlib import ExitStack
from decimal import Decimal as D
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / 'experiments/001-differences_solver/evaluate_differences_strategy.py'
spec = importlib.util.spec_from_file_location('evaluation_engine_under_test', ENGINE)
engine = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine
spec.loader.exec_module(engine)


class TestEvaluationEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.deps = engine._dependencies()

    def setUp(self):
        # Los tests inspeccionan los resultados; no vuelcan campañas simuladas.
        self.console = io.StringIO()
        console_patch = patch('sys.stdout', self.console)
        console_patch.start()
        self.addCleanup(console_patch.stop)

    def parameters(self, directory, **changes):
        d = self.deps
        params = dict(strategy=d.strategies.EstrategiaMaximizarAcierto(), horizon=1,
            success_trajectory=None, failure_trajectory=None,
            initial_price=d.Price(D('1.25000'), D('1.25012')), R=D('.00100'),
            spread=D('.00012'), lots_max=.1, pip_size=D('.00001'),
            results_dir=directory, open_word=False)
        params.update(changes)
        return params

    def reports(self, stack, events):
        # La mayoría de tests no generan Word: prueban coordinación y orden.
        def write(rows, folder, header, deps):
            events.append('write')
            (folder/'informe.docx').write_bytes(b'double de informe')
        def verify(rows, folder, deps):
            events.append('verify')
        def clean(rows, folder, deps):
            events.append('clean')
            (folder/'_imagenes_temporales').rmdir()
        stack.enter_context(patch.object(engine, '_write_report', side_effect=write))
        stack.enter_context(patch.object(engine, '_verify_report', side_effect=verify))
        stack.enter_context(patch.object(engine, '_clean_images', side_effect=clean))

    def fake_row(self, model, scenario, ta, tf, bn, title, folder, deps):
        return dict(id=scenario.id, directions=scenario.directions, titulo=title,
            status='INFEASIBLE', solver_status='INFEASIBLE', motivo='sin gráfico',
            imagen=None, graphic_error=None, calls=1, problem=None, result=None)

    def test_ev01_exhaustividad_horizonte_cinco(self):
        scenarios = engine.generate_scenarios(5)
        self.assertEqual(len(scenarios), 32)
        self.assertEqual([s.id for s in scenarios], [f'S{i:02d}' for i in range(1,33)])
        self.assertEqual(len({s.directions for s in scenarios}), 32)
        self.assertTrue(all(len(s.directions) == 5 for s in scenarios))
        self.assertEqual(scenarios[0].directions, ('SUBE',)*5)
        self.assertEqual(scenarios[-1].directions, ('BAJA',)*5)

    def test_ev02_otros_horizontes_y_validacion(self):
        for n in (1, 2, 3, 6):
            scenarios = engine.generate_scenarios(n)
            self.assertEqual(len(scenarios), 2**n)
            self.assertEqual(len(set(s.directions for s in scenarios)), 2**n)
        for n in (0,-1,True,2.5,'5'):
            with self.subTest(n=n), self.assertRaises((TypeError, ValueError)):
                engine.generate_scenarios(n)

    def test_ev03_ev05_ev06_ev07_transporte_y_aislamiento(self):
        d = self.deps
        strategy = d.strategies.EstrategiaMaximizarEquityConTrayectoriaFallo(
            d.strategies.ObjetivoEquity.FINAL)
        previous = d.CompraPasada(7,'previa',D('1.24950'),.02)
        snapshots, models = [], []
        def observe(model, scenario, ta, tf, bn, title, folder, deps):
            snapshots.append((ta,tf,bn))
            models.append(model)
            self.assertIs(model._estrategia,strategy)
            self.assertEqual(strategy._objetivo,d.strategies.ObjetivoEquity.FINAL)
            self.assertEqual(model._precio_inicial.bid,D('1.25000'))
            self.assertEqual(model._spread,D('.00012'))
            self.assertEqual(model._lots_max,.1)
            self.assertEqual(model._pip_size,D('.00001'))
            self.assertIsNot(model._posiciones_pasadas[0],previous)
            return self.fake_row(model,scenario,ta,tf,bn,title,folder,deps)
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            events=[]
            self.reports(stack,events)
            stack.enter_context(patch.object(engine,'_resolve_case',side_effect=observe))
            ta,tf=[0,0],[0,-2]
            result=engine.evaluate(**self.parameters(temp,strategy=strategy,horizon=2,
                success_trajectory=ta,failure_trajectory=tf,posiciones_pasadas=[previous],bn_acumulado=.3))
            self.assertEqual((result.expected_cases,result.executed_cases),(4,4))
            self.assertEqual(result.status_counts,{'INFEASIBLE':4})
            self.assertEqual(ta,[0,0]); self.assertEqual(tf,[0,-2])
            self.assertEqual((previous.ticket,previous.open,previous.lots_max),(7,D('1.24950'),.02))
            self.assertEqual(len({id(m) for m in models}),4)
            self.assertEqual(len({id(m._posiciones_pasadas[0]) for m in models}),4)
            self.assertEqual(len({id(t[0]) for t in snapshots}),4)
            self.assertEqual(len({id(t[1]) for t in snapshots}),4)
            for model, scenario in zip(models,engine.generate_scenarios(2)):
                previous_bid=D('1.25000')
                for a,f,direction in zip(model._precios_acierto,model._precios_fallo,scenario.directions):
                    move=D('.00100') if direction=='SUBE' else -D('.00100')
                    self.assertEqual(a.bid,previous_bid+move)
                    self.assertEqual(f.bid,previous_bid-move)
                    self.assertEqual(a.ask-a.bid,D('.00012'))
                    self.assertEqual(f.ask-f.bid,D('.00012'))
                    previous_bid=a.bid
            self.assertEqual(events,['write','verify','clean'])

    def test_ev04_dos_estrategias_reales_y_estado_real(self):
        d=self.deps
        strategies=(d.strategies.EstrategiaMaximizarAcierto(),d.strategies.EstrategiaMaxFallo())
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            self.reports(stack,[])
            draw=stack.enter_context(patch.object(engine,'_draw'))
            for strategy in strategies:
                result=engine.evaluate(**self.parameters(temp,strategy=strategy,
                    success_trajectory=[0],failure_trajectory=None))
                self.assertEqual(result.status_counts,{'OPTIMAL':2})
                self.assertTrue(all(r['calls']==1 for r in result.cases))
                self.assertTrue(all(r['problem'].trayectoria_fallo is None for r in result.cases))
                self.assertTrue(all(r['problem'].trayectoria_acierto==(0,) for r in result.cases))
            self.assertEqual(draw.call_count,4)

    def test_ev07_factoria_para_estrategia_con_estado(self):
        base=self.deps.strategies.SolverEstrategia
        class Stateful(base):
            @property
            def escenario_trayectoria(self): return 'a'
            def aplicar(self,*args,**kwargs): raise AssertionError('No debe ejecutarse en este test')
        original=Stateful()
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            self.reports(stack,[])
            stack.enter_context(patch.object(engine,'_resolve_case',side_effect=self.fake_row))
            with self.assertRaisesRegex(ValueError,'strategy_factory'):
                engine.evaluate(**self.parameters(temp,strategy=original))
            factory=Mock(side_effect=Stateful)
            engine.evaluate(**self.parameters(temp,strategy=original,strategy_factory=factory))
            self.assertEqual(factory.call_count,2)
            with self.assertRaisesRegex(ValueError,'instancia nueva'):
                engine.evaluate(**self.parameters(temp,strategy=original,strategy_factory=lambda: original))

    def test_ev08_ev09_estados_sin_lecturas_ni_graficos_ficticios(self):
        d=self.deps
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            for name in ('INFEASIBLE','UNBOUNDED','ABNORMAL','MODEL_INVALID','NOT_SOLVED'):
                context=Mock()
                observation=dict(calls=1,status=getattr(d.Solver,name),context=context,pair=None)
                with patch.object(engine,'_call_solver',return_value=observation), patch.object(engine,'_draw') as draw:
                    row=engine._resolve_case(Mock(),engine.Scenario('S01',('SUBE',)),None,None,0,'caso',Path(temp),d)
                self.assertEqual(row['solver_status'],name)
                self.assertEqual(row['status'],name)
                draw.assert_not_called(); context.lp.VerifySolution.assert_not_called()
            for name in ('OPTIMAL','FEASIBLE'):
                lp=Mock()
                lp.VerifySolution.return_value=True
                lp.Objective.return_value.Value.return_value=1.5
                lp.Objective.return_value.BestBound.return_value=2
                observation=dict(calls=1,status=getattr(d.Solver,name),
                    context=SimpleNamespace(lp=lp,EQ={}),pair=('problem','result'))
                with patch.object(engine,'_call_solver',return_value=observation), patch.object(engine,'_draw') as draw:
                    row=engine._resolve_case(Mock(),engine.Scenario('S01',('SUBE',)),None,None,0,'caso',Path(temp),d)
                self.assertEqual(row['solver_status'],name)
                self.assertEqual(row['status'],name)
                draw.assert_called_once()
            with patch.object(engine,'_call_solver',side_effect=RuntimeError('fallo controlado')):
                row=engine._resolve_case(Mock(),engine.Scenario('S01',('SUBE',)),None,None,0,'caso',Path(temp),d)
            self.assertEqual(row['status'],'ERROR')
            self.assertIn('fallo controlado',row['motivo'])
            with patch.object(engine,'_call_solver',return_value=observation), patch.object(engine,'_draw',side_effect=RuntimeError('dibujo')):
                row=engine._resolve_case(Mock(),engine.Scenario('S01',('SUBE',)),None,None,0,'caso',Path(temp),d)
            self.assertEqual(row['solver_status'],'FEASIBLE')
            self.assertEqual(row['status'],'ERROR_GRAFICO')

    def test_ev09_draw_utiliza_forexdrawing_y_cierra_figuras(self):
        d=self.deps
        figure=d.plt.figure(figsize=(11,11))
        row=dict(id='S01',titulo='Caso',solver_status='FEASIBLE',problem=object(),result=object())
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            folder=Path(temp); (folder/'_imagenes_temporales').mkdir()
            drawing=Mock(); drawing.draw.return_value=figure
            with patch.object(d,'ForexDrawing',return_value=drawing):
                engine._draw(row,folder,d)
            drawing.draw.assert_called_once_with(row['problem'],row['result'],
                titulo='Caso · FACTIBLE NO ÓPTIMA',mostrar=False,tolerancia_equity=engine.TOL)
            self.assertTrue(row['imagen'].exists())
        d.plt.close(figure)

    def test_ev10_ev11_word_real_avisos_imagenes_limpieza_y_no_borrar_ajenos(self):
        from PIL import Image
        d=self.deps
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            folder=Path(temp); images=folder/'_imagenes_temporales'; images.mkdir()
            image=images/'S01.png'; Image.new('RGB',(20,10),'red').save(image)
            rows=[dict(id='S01',titulo='S01 · SUBE',status='FEASIBLE',imagen=image,
                       dimensiones=(20,10),sha256=hashlib.sha256(image.read_bytes()).hexdigest()),
                  dict(id='S02',titulo='S02 · BAJA',status='INFEASIBLE',imagen=None,motivo='sin gráfico')]
            engine._write_report(rows,folder,'Encabezado parametrizado',d)
            engine._verify_report(rows,folder,d)
            doc=d.Document(folder/'informe.docx')
            self.assertEqual(doc.sections[0].header.paragraphs[0].text,'Encabezado parametrizado')
            self.assertFalse(doc.tables)
            self.assertEqual(len(doc.inline_shapes),1)
            self.assertIn('FACTIBLE NO ÓPTIMA','\n'.join(p.text for p in doc.paragraphs))
            alien=images/'ajeno.txt'; alien.write_text('conservar')
            with self.assertRaises(ValueError): engine._clean_images(rows,folder,d)
            self.assertTrue(alien.exists()); self.assertTrue(image.exists())
            alien.unlink()  # Archivo creado exclusivamente por este test.
            alien_png=images/'ajeno.png'; Image.new('RGB',(2,2),'blue').save(alien_png)
            with self.assertRaises(ValueError): engine._clean_images(rows,folder,d)
            self.assertTrue(alien_png.exists()); self.assertTrue(image.exists())
            alien_png.unlink()
            old_hash=rows[0]['sha256']; rows[0]['sha256']='hash incorrecto'
            with self.assertRaises(AssertionError): engine._clean_images(rows,folder,d)
            self.assertTrue(image.exists())
            rows[0]['sha256']=old_hash
            engine._clean_images(rows,folder,d)
            self.assertEqual({p.name for p in folder.iterdir()},{'informe.docx'})
            d.reference.verificar_word(rows,folder,png=False)

    def test_ev12_apertura_una_vez_despues_de_verificacion_y_limpieza(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            events=[]; self.reports(stack,events)
            stack.enter_context(patch.object(engine,'_resolve_case',side_effect=self.fake_row))
            def opening(path):
                self.assertTrue(path.is_file())
                self.assertFalse((path.parent/'_imagenes_temporales').exists())
                events.append('open'); return engine.WordOpening(True,True,'doble')
            opened=stack.enter_context(patch.object(engine,'_open_word',side_effect=opening))
            result=engine.evaluate(**self.parameters(temp,open_word=True))
            self.assertEqual(events,['write','verify','clean','open'])
            opened.assert_called_once_with(result.report_path)
            engine.evaluate(**self.parameters(temp,open_word=False))
            self.assertEqual(opened.call_count,1)

    def test_ev12_no_abrir_informe_fallido_conserva_evidencia(self):
        for failure in ('_write_report','_verify_report','_clean_images'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
                self.reports(stack,[])
                stack.enter_context(patch.object(engine,'_resolve_case',side_effect=self.fake_row))
                stack.enter_context(patch.object(engine,failure,side_effect=RuntimeError('fallo informe')))
                opened=stack.enter_context(patch.object(engine,'_open_word'))
                with self.assertRaisesRegex(RuntimeError,'fallo informe'):
                    engine.evaluate(**self.parameters(temp,open_word=True))
                opened.assert_not_called()
                self.assertEqual(len(list(Path(temp).iterdir())),1)

    def test_ev13_fallo_apertura_no_invalida_word(self):
        original_open = engine._open_word
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            self.reports(stack,[])
            stack.enter_context(patch.object(engine,'_resolve_case',side_effect=self.fake_row))
            stack.enter_context(patch.object(engine,'_open_word',return_value=engine.WordOpening(True,error='sin Word')))
            result=engine.evaluate(**self.parameters(temp,open_word=True))
            self.assertTrue(result.report_path.is_file())
            self.assertFalse(result.word_opening.sent)
            self.assertEqual(result.word_opening.error,'sin Word')
            with patch.object(engine,'_find_word',return_value=Path('word.exe')), patch.object(engine.subprocess,'Popen',side_effect=OSError('sin escritorio')):
                opening=original_open(result.report_path)
            self.assertFalse(opening.sent); self.assertIn('sin escritorio',opening.error)
            with patch.object(engine,'_find_word',return_value=Path('word.exe')), patch.object(engine.subprocess,'Popen') as launch:
                opening=original_open(result.report_path)
                launch.assert_called_once_with(['word.exe',str(result.report_path)],shell=False)
                self.assertTrue(opening.sent)
                self.assertFalse(opening.confirmed)

    def test_ev14_importar_no_resuelve_crea_archivos_ni_ventanas(self):
        code = """
import importlib.util, pathlib, sys
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('isolated_engine',sys.argv[1])
module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module
with patch('subprocess.Popen',side_effect=AssertionError('apertura')):
 spec.loader.exec_module(module)
assert not list(pathlib.Path.cwd().iterdir())
assert not any(n.split('.')[0] in ('ortools','matplotlib','docx','lp_model') for n in sys.modules)
"""
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            result=subprocess.run([sys.executable,'-B','-c',code,str(ENGINE)],cwd=temp,
                                  capture_output=True,text=True,check=False)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_ev15_nueva_ejecucion_conserva_informe_anterior_y_continua_errores(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp, ExitStack() as stack:
            self.reports(stack,[])
            def resolve(*args):
                row=self.fake_row(*args)
                if row['id']=='S01': row.update(status='ERROR',solver_status='ERROR',motivo='error controlado')
                return row
            stack.enter_context(patch.object(engine,'_resolve_case',side_effect=resolve))
            first=engine.evaluate(**self.parameters(temp))
            first.report_path.write_bytes(b'comentarios del propietario')
            second=engine.evaluate(**self.parameters(temp))
            self.assertNotEqual(first.report_path,second.report_path)
            self.assertEqual(first.report_path.read_bytes(),b'comentarios del propietario')
            self.assertEqual(second.executed_cases,2)
            self.assertEqual(second.status_counts,{'ERROR':1,'INFEASIBLE':1})

    def test_configuracion_global_invalida_no_inicia_campana(self):
        changes=({'horizon':0},{'lots_max':.2},{'pip_size':D('.0001')},
                 {'R':D('-1')},{'spread':D('.00013')},{'success_trajectory':[]},
                 {'failure_trajectory':[float('nan')]},{'strategy':None},
                 {'bn_acumulado':float('inf')},{'open_word':'no'},{'solver_name':'inexistente'})
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            for change in changes:
                with self.subTest(change=change), self.assertRaises((TypeError,ValueError)):
                    engine.evaluate(**self.parameters(temp,**change))
                self.assertEqual(list(Path(temp).iterdir()),[])


if __name__=='__main__':
    unittest.main(verbosity=2)
