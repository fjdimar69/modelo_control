"""SPEC-006F: 8 escenarios x 6 suelos; un único Word gráfico por ejecución.

Desde la raíz, PowerShell:
    $env:PYTHONPATH='src'
    ./env311/Scripts/python.exe -B experiments/001-differences_solver/experimentos_seis_trayectorias_fallo.py

--autotest verifica infraestructura con N=5, sin resultados persistentes.
No se ejecutan búsquedas, otros modelos u objetivos ni se aplican decisiones.
Los imports del experimento previo están protegidos por su __main__.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import importlib.util
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import traceback
import unittest
from uuid import uuid4
from zipfile import ZipFile


RAIZ = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent / 'resultados' / 'seis_trayectorias_fallo'
TOL = 1e-6
# Los identificadores son propios de SPEC-006F, no los del catálogo anterior.
TRAYECTORIAS = {
    'T01': tuple(map(D, ('-2.0', '0.0', '1.0', '2.0', '3.0'))),
    'T02': tuple(map(D, ('-2.0', '0.0', '0.0', '0.0', '0.0'))),
    'T03': tuple(map(D, ('-1.64', '0.0', '0.0', '0.0', '0.0'))),
    'T04': tuple(map(D, ('-1.64', '0.0', '1.0', '2.0', '3.0'))),
    'T05': tuple(map(D, ('-1.12', '0.0', '0.0', '0.0', '0.0'))),
    'T06': tuple(map(D, ('-1.12', '0.0', '1.0', '2.0', '3.0'))),
}


def exigir(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)


def cargar():
    """Reutiliza fixtures y auditores; no llama a ejecutar/main del anterior."""
    global anterior, plt, Document, Mm, Pt, ForexDrawing, Solver, Estrategia, Modo
    nombre = '_fixtures_006f'
    spec = importlib.util.spec_from_file_location(nombre, Path(__file__).with_name(
        'experimentos_seleccion_trayectoria_fallo.py'))
    anterior = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = anterior
    spec.loader.exec_module(anterior)
    anterior.cargar_dependencias()
    plt, Document = anterior.plt, anterior.Document
    Mm, Pt = anterior.Mm, anterior.Pt
    ForexDrawing, Solver = anterior.ForexDrawing, anterior.pywraplp.Solver
    Estrategia, Modo = anterior.Estrategia, anterior.ObjetivoEquity.SUMA_PONDERADA
    exigir(tuple(e.id for e in anterior.ESCENARIOS) == tuple(f'{i:02}' for i in range(1, 9)),
           'El catálogo anterior ha cambiado')
    exigir(all(len(e.movimientos) == 5 for e in anterior.ESCENARIOS), 'Horizonte distinto de cinco')
    exigir(anterior.SPREAD == D('.00012') and anterior.PASO == D('.00100')
           and anterior.PUNTO == D('.00001') and anterior.MAX_LOTES == D('.10'),
           'Parámetros anteriores distintos de los auditados')


def comprobar_formulacion(lp, eq):
    """Comprueba las filas reales, sin añadir restricciones al experimento."""
    nombres = {c.name(): c for c in lp.constraints()}
    comparaciones = [c for c in lp.constraints() if c.name().startswith('equity_acierto_ge_fallo_')]
    exigir(len(comparaciones) == 4, 'Se requieren cuatro comparaciones k=2..5')
    for k in range(2, 6):
        c = nombres.get(f'equity_acierto_ge_fallo_{k}')
        exigir(c is not None and c.lb() == 0 and c.ub() == lp.infinity(), 'Índice/sentido incorrecto')
        for key, var in eq.items():
            esperado = 1 if key == (k, 'a') else -1 if key == (k, 'f') else 0
            exigir(c.GetCoefficient(var) == esperado, 'Comparación con variable incorrecta')
    exigir('equity_acierto_ge_fallo_1' not in nombres
           and 'equity_acierto_ge_fallo_0' not in nombres, 'Comparación prohibida en k=0/1')


def prevalidar():
    """Audita solo la formulación específica: 5 suelos + 4 filas + objetivo."""
    for previas in (False, True):
        lp = Solver.CreateSolver('SCIP')
        exigir(lp is not None, 'SCIP no disponible')
        inf = lp.infinity()
        eq = {0: lp.NumVar(-inf, inf, 'EQ0')}
        eq.update({(k, s): lp.NumVar(-inf, inf, f'EQ{k}{s}')
                   for k in range(1, 6) for s in ('a', 'f')})
        pisos = list(map(float, TRAYECTORIAS['T02']))
        Estrategia(Modo).aplicar(lp, eq, 5, None, pisos, previas)
        exigir(lp.NumConstraints() == 10, 'Restricción específica adicional inesperada')
        comprobar_formulacion(lp, eq)
        nombres = {c.name(): c for c in lp.constraints()}
        for k, piso in enumerate(pisos, 1):
            c = nombres[f'trayectoria_EQ{k}f']
            exigir((c.lb(), c.ub()) == (piso, inf), 'Suelo incorrecto')
            for key, var in eq.items():
                exigir(c.GetCoefficient(var) == int(key == (k, 'f')), 'Variable de suelo incorrecta')
        objetivo = nombres['objetivo_def']
        for k in range(1, 6):
            exigir(objetivo.GetCoefficient(eq[k, 'a']) == -(6-k)
                   and objetivo.GetCoefficient(eq[k, 'f']) == 0, 'Pesos de objetivo incorrectos')
        exigir(all(c.GetCoefficient(eq[0]) == 0 for c in lp.constraints()), 'Restricción en raíz')


def etiqueta(escenario, trayectoria):
    tf = ', '.join(map(str, TRAYECTORIAS[trayectoria]))
    return f'E{escenario.id}-{trayectoria} · {escenario.titulo} · Tf=[{tf}]'


def resolver(escenario, trayectoria, carpeta):
    """Una sola llamada al backend por par, siempre con un problema nuevo."""
    r = dict(id=f'E{escenario.id}-{trayectoria}', titulo=etiqueta(escenario, trayectoria),
             status='ERROR', motivo='', imagen=None, llamadas=0)
    try:
        modelo, entrada, bn = anterior.preparar(escenario)
        exigir(type(modelo) is anterior.DifferencesSolver, 'Modelo no autorizado')
        exigir(modelo._estrategia._objetivo is Modo, 'Objetivo no autorizado')
        tf = list(map(float, TRAYECTORIAS[trayectoria]))
        exigir(len(tf) == len(modelo._precios_acierto) == 5, 'N debe ser cinco')
        # Observación sin sustituir el cálculo ni modificar la clase del solver.
        from unittest.mock import patch
        solve_real = Solver.Solve
        def contar(lp, *args, **kwargs):
            r['llamadas'] += 1
            return solve_real(lp, *args, **kwargs)
        with patch.object(Solver, 'Solve', contar):
            registro = anterior.observador.resolver_observando(modelo, bn, ta=None, tf=tf)
        ctx = registro['ctx']
        comprobar_formulacion(ctx.lp, ctx.EQ)
        estados = {getattr(Solver, s): s for s in (
            'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNBOUNDED', 'ABNORMAL', 'NOT_SOLVED')}
        r['status'] = estados.get(registro['status'], f'DESCONOCIDO ({registro["status"]})')
        exigir(r['llamadas'] == 1, 'Número inesperado de resoluciones')
        if registro['par'] is None:
            exigir(registro['status'] not in (Solver.OPTIMAL, Solver.FEASIBLE), 'Falta solución')
            r['motivo'] = 'sin gráfico'
            return r
        problema, resultado = registro['par']
        exigir(registro['status'] in (Solver.OPTIMAL, Solver.FEASIBLE), 'Estado no válido para dibujar')
        exigir(problema.trayectoria_acierto is None
               and registro['argumentos']['trayectoria_acierto'] is None, 'Ta debe permanecer ausente')
        exigir(ctx.lp.VerifySolution(TOL, False), 'Solución no verificable')
        for k in range(1, 6):
            a, f = ctx.EQ[k, 'a'].solution_value(), ctx.EQ[k, 'f'].solution_value()
            exigir(f >= tf[k-1]-TOL, f'Suelo incumplido en k={k}')
            if k >= 2:
                exigir(a >= f-TOL, f'EQa<EQf en k={k}')
        j = sum((6-k)*ctx.EQ[k, 'a'].solution_value() for k in range(1, 6))
        exigir(abs(j-ctx.lp.Objective().Value()) <= TOL, 'Objetivo inconsistente')
        if registro['status'] == Solver.OPTIMAL:
            anterior.auditor.TestEstrategiaEquity().comprobar(modelo, registro, bn, Modo, tf)
        else:
            r['motivo'] = 'FACTIBLE NO ÓPTIMA'
        figuras_antes = set(plt.get_fignums())
        try:
            fig = ForexDrawing().draw(problema, resultado,
                titulo=r['titulo']+'\nDifferencesSolver · SUMA_PONDERADA'+(
                    ' · FACTIBLE NO ÓPTIMA' if registro['status'] == Solver.FEASIBLE else ''),
                mostrar=False, tolerancia_equity=TOL)
            ruta = carpeta / '_imagenes_temporales' / (r['id']+'.png')
            fig.savefig(ruta, dpi=150)
            from PIL import Image
            with Image.open(ruta) as img:
                r['dimensiones'] = img.size
                img.verify()
            exigir(min(r['dimensiones']) >= 1500, 'Imagen de resolución insuficiente')
            r.update(imagen=ruta, sha256=hashlib.sha256(ruta.read_bytes()).hexdigest())
        finally:
            for numero in set(plt.get_fignums())-figuras_antes:
                plt.close(numero)
    except Exception as exc:
        r.update(status='ERROR', motivo=f'{type(exc).__name__}: {exc}', imagen=None)
        traceback.print_exc()
    finally:
        print(f'{r["id"]}: {r["status"]} {r["motivo"]}', flush=True)
    return r


def escribir_word(filas, carpeta):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(420), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(12)
    sec.left_margin = sec.right_margin = Mm(14)
    doc.styles['Normal'].font.name = 'Arial'
    doc.styles['Normal'].font.size = Pt(11)
    sec.header.paragraphs[0].text = 'DifferencesSolver · SUMA_PONDERADA · N=5'
    doc.core_properties.title = 'SPEC-006F — Seis trayectorias de fallo'
    for i, r in enumerate(filas):
        if i:
            doc.add_page_break()
        doc.add_heading(r['titulo'], level=1)
        if r['imagen'] is not None:
            ancho, alto = r['dimensiones']
            # Reserva espacio para título y pie; conserva la proporción real.
            escala = min(390/ancho, 225/alto)
            doc.add_picture(str(r['imagen']), width=Mm(ancho*escala))
            doc.add_paragraph(f'Figura {i+1:02d} · {r["id"]} · '+(
                'FACTIBLE NO ÓPTIMA' if r['status'] == 'FEASIBLE' else 'ÓPTIMA'), style='Caption')
        else:
            doc.add_paragraph(f'{r["status"]} — {r["motivo"]}')
    with (carpeta/'informe.docx').open('xb') as archivo:
        doc.save(archivo)


def verificar_word(filas, carpeta, png=True):
    from docx.oxml.ns import qn
    from PIL import Image
    ruta = carpeta/'informe.docx'
    with ZipFile(ruta) as z:
        exigir(z.testzip() is None, 'DOCX corrupto')
    doc = Document(ruta)
    exigir(not doc.tables, 'El Word no debe contener tablas')
    esperado = []
    for i, r in enumerate(filas):
        if i:
            esperado.append('')
        esperado.append(r['titulo'])
        if r['imagen'] is not None:
            esperado.extend(['', f'Figura {i+1:02d} · {r["id"]} · '+(
                'FACTIBLE NO ÓPTIMA' if r['status'] == 'FEASIBLE' else 'ÓPTIMA')])
        else:
            esperado.append(f'{r["status"]} — {r["motivo"]}')
    exigir([p.text for p in doc.paragraphs] == esperado, 'Cobertura, identificación u orden incorrectos')
    imagenes = [r for r in filas if r['imagen'] is not None]
    exigir(len(doc.inline_shapes) == len(imagenes), 'Cobertura gráfica incorrecta')
    for shape, r in zip(doc.inline_shapes, imagenes):
        blips = shape._inline.xpath('.//a:blip')
        exigir(len(blips) == 1 and blips[0].get(qn('r:link')) is None, 'Imagen enlazada')
        rel = doc.part.rels[blips[0].get(qn('r:embed'))]
        exigir(not rel.is_external and rel.reltype.endswith('/image'), 'Relación de imagen inválida')
        blob = rel.target_part.blob
        exigir(hashlib.sha256(blob).hexdigest() == r['sha256'], 'Imagen incrustada incorrecta')
        if png:
            exigir(blob == r['imagen'].read_bytes(), 'PNG distinto de imagen incrustada')
        with Image.open(BytesIO(blob)) as img:
            exigir(img.size == r['dimensiones'], 'Dimensiones distintas')
            img.verify()


def limpiar(filas, carpeta):
    """Solo elimina PNG propios después de verificar el documento completo."""
    verificar_word(filas, carpeta)
    temporal = (carpeta/'_imagenes_temporales').resolve()
    exigir(temporal.parent == carpeta.resolve(), 'Directorio temporal fuera de ejecución')
    for ruta in temporal.iterdir():
        exigir(ruta.parent.resolve() == temporal and ruta.suffix == '.png'
               and not ruta.is_symlink() and ruta.is_file(), 'Archivo temporal inesperado')
    for ruta in temporal.iterdir():
        ruta.unlink()
    temporal.rmdir()
    verificar_word(filas, carpeta, png=False)
    exigir({p.name for p in carpeta.iterdir()} == {'informe.docx'}, 'Salidas adicionales inesperadas')


def argumentos(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--escenarios', nargs='+', choices=[f'{i:02}' for i in range(1, 9)])
    p.add_argument('--trayectorias', nargs='+', choices=list(TRAYECTORIAS))
    p.add_argument('--autotest', action='store_true', help='Comprobaciones N=5 sin conservar resultados')
    return p.parse_args(argv)


class TestInfraestructura(unittest.TestCase):
    def test_catalogo_filtros_y_estado(self):
        self.assertEqual(len(TRAYECTORIAS), 6)
        self.assertTrue(all(len(t) == 5 for t in TRAYECTORIAS.values()))
        self.assertEqual(argumentos(['--escenarios', '06', '--trayectorias', 'T05']).escenarios, ['06'])
        for e in anterior.ESCENARIOS:
            a, entrada, bn = anterior.preparar(e)
            b, otra, bn2 = anterior.preparar(e)
            self.assertIsNot(a, b)
            self.assertEqual(entrada, otra)
            self.assertEqual(bn, bn2)

    def test_formulacion_y_asignaciones(self):
        prevalidar()
        # Misma T02: EQa1 negativo e inferior a EQf1 es admisible.
        # Cada violación posterior se prueba aisladamente, incluidos 2 y 5.
        for violacion in (None, 2, 3, 4, 5):
            lp = Solver.CreateSolver('SCIP')
            eq = {0: lp.NumVar(-100, -100, 'EQ0')}
            for k in range(1, 6):
                a, f = (-3, 0) if k == 1 else (0, 1 if k == violacion else 0)
                eq[k, 'a'] = lp.NumVar(a, a, f'EQ{k}a')
                eq[k, 'f'] = lp.NumVar(f, f, f'EQ{k}f')
            Estrategia(Modo).aplicar(lp, eq, 5, None, list(map(float, TRAYECTORIAS['T02'])), False)
            self.assertEqual(lp.Solve(), Solver.OPTIMAL if violacion is None else Solver.INFEASIBLE)

    def test_word_cobertura_integridad_y_limpieza(self):
        # Un caso real N=5 y un aviso: mismo código de escritura/verificación.
        with tempfile.TemporaryDirectory(dir=RAIZ) as tmp:
            carpeta = Path(tmp)
            (carpeta/'_imagenes_temporales').mkdir()
            r = resolver(anterior.ESCENARIOS[0], 'T02', carpeta)
            self.assertEqual(r['status'], 'OPTIMAL')
            self.assertIsNotNone(r['imagen'])
            aviso = dict(id='E01-T01', titulo=etiqueta(anterior.ESCENARIOS[0], 'T01'),
                         status='ERROR', motivo='aviso de prueba de infraestructura', imagen=None)
            filas = [r, aviso]
            escribir_word(filas, carpeta)
            verificar_word(filas, carpeta)
            copia = r['sha256']
            r['sha256'] = 'hash deliberadamente incorrecto'
            with self.assertRaises(AssertionError):
                limpiar(filas, carpeta)
            self.assertTrue(r['imagen'].exists())
            r['sha256'] = copia
            limpiar(filas, carpeta)


def main(argv=None):
    args = argumentos(argv)
    cargar()
    if args.autotest:
        pruebas = unittest.defaultTestLoader.loadTestsFromTestCase(TestInfraestructura)
        return 0 if unittest.TextTestRunner(verbosity=2).run(pruebas).wasSuccessful() else 1
    prevalidar()
    escenarios = [e for e in anterior.ESCENARIOS if not args.escenarios or e.id in args.escenarios]
    trayectorias = [t for t in TRAYECTORIAS if not args.trayectorias or t in args.trayectorias]
    carpeta = BASE / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ_')+uuid4().hex[:8])
    carpeta.mkdir(parents=True, exist_ok=False)
    (carpeta/'_imagenes_temporales').mkdir()
    print(f'Ejecución: {carpeta}\nMatriz: {len(escenarios)} x {len(trayectorias)}', flush=True)
    filas = [resolver(e, t, carpeta) for e in escenarios for t in trayectorias]
    escribir_word(filas, carpeta)
    limpiar(filas, carpeta)
    estados = Counter(r['status'] for r in filas)
    print(f'Casos: {len(filas)}; resoluciones: {sum(r["llamadas"] for r in filas)}; estados: {dict(estados)}', flush=True)
    print(f'Gráficos: {sum(r["imagen"] is not None for r in filas)}; Word verificado: {carpeta/"informe.docx"}', flush=True)
    return 0 if all(r['status'] in ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE') for r in filas) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        print('Fallo de ejecución o informe: se conserva la evidencia disponible; no se borran ejecuciones anteriores.', flush=True)
        sys.exit(1)
