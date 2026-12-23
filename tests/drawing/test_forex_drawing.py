"""SPEC-007A: fixtures sintéticos de dibujo, sin inventar soluciones del solver."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from common.price import Price
from drawing.forex_drawing import ForexDrawing
from lp_model.resultado import (
    CierreResultado, MagnitudesEscenario, PosicionResultado,
    ProblemaSolver, ResultadoSolver,
)


def fixture(n=2, ta=None, tf=None, uso=None, eq_a=7.6, eq_f=-11.2, crudo=True):
    def precio(valor):
        bid = Decimal(str(valor))
        return Price(bid, bid + Decimal('0.00012'))
    p = ProblemaSolver(
        precio(1.25), tuple(precio(1.25 + .001 * k) for k in range(1, n + 1)),
        tuple(precio(1.25 + .001 * (k - 2)) for k in range(1, n + 1)),
        ta, tf, (), uso_trayectorias=uso,
    )
    s = ResultadoSolver(0, 0, 0, 0, {
        (k, lado): MagnitudesEscenario(0, 0, round(eq, 2),
                                      eq_sin_redondear=eq if crudo else None)
        for k in range(1, n + 1) for lado, eq in (('a', eq_a), ('f', eq_f))
    }, ())
    return p, s


class TestForexDrawing(unittest.TestCase):
    def tearDown(self):
        plt.close('all')

    def dibujar(self, *args, **kwargs):
        fig = ForexDrawing().draw(*args, mostrar=False, **kwargs)
        fig.canvas.draw()
        textos = [t for t in fig.axes[2].texts if t.get_gid() == 'comparacion-trayectoria']
        return fig, textos

    def test_ausencia_cero_e_ignorada_son_distintos(self):
        for ta, uso, fragmento in (
            (None, 'ignorada', 'Ta -'),
            ((0., 0.), 'ignorada', 'Ta 0.00 (ignorada)'),
            ((0., 0.), 'suelo', '>= Ta 0.00'),
        ):
            with self.subTest(ta=ta, uso=uso):
                _, textos = self.dibujar(*fixture(ta=ta, tf=(-12., -12.),
                    uso={'a': uso, 'f': 'suelo'}))
                self.assertIn(fragmento, textos[0].get_text())
                if ta is None:
                    self.assertIn('sin trayectoria', textos[0].get_text())
                self.assertIn('EQf -11.20 >= Tf -12.00', textos[1].get_text())
                if uso == 'ignorada':
                    self.assertEqual(textos[0].get_color(), ForexDrawing._COLOR_TRAYECTORIA)

    def test_suelos_signos_igualdad_incumplimiento_y_tolerancia(self):
        for eq, piso, cumple in ((-2., -3., True), (0., 0., True),
                                (3., 2., True), (-1., 0., False),
                                (2., 2., True), (-.0000005, 0., True),
                                (-.000002, 0., False)):
            with self.subTest(eq=eq, piso=piso):
                _, textos = self.dibujar(*fixture(n=1, ta=(piso,), eq_a=eq,
                    uso={'a': 'suelo', 'f': 'ignorada'}))
                texto = textos[0]
                self.assertIn('>=' if cumple else ' < ', texto.get_text())
                self.assertEqual(texto.get_color(), ForexDrawing._COLOR_TRAYECTORIA_OK
                                 if cumple else ForexDrawing._COLOR_TRAYECTORIA_FAIL)
                if eq < piso and cumple:
                    self.assertIn('tol', texto.get_text())
                if eq == -.000002:
                    self.assertIn('-0.000002', texto.get_text())

    def test_no_inferir_uso_ni_evaluar_eq_redondeada(self):
        for uso, crudo, motivo in ((None, True, 'uso desconocido'),
                                   ({'a': 'suelo'}, False, 'EQ redondeada'),
                                   ({'a': 'otro criterio'}, True, 'otro criterio')):
            with self.subTest(uso=uso, crudo=crudo):
                _, textos = self.dibujar(*fixture(n=1, ta=(0.,), uso=uso, crudo=crudo))
                self.assertNotIn('>=', textos[0].get_text())
                self.assertIn(motivo, textos[0].get_text())
                self.assertEqual(textos[0].get_color(), ForexDrawing._COLOR_TRAYECTORIA)

    def test_dos_filas_ambas_una_o_ninguna_sin_raiz(self):
        for a, f in (('suelo', 'suelo'), ('suelo', 'ignorada'),
                     ('ignorada', 'suelo'), ('ignorada', 'ignorada')):
            _, textos = self.dibujar(*fixture(ta=(0., 0.), tf=(-12., -12.),
                uso={'a': a, 'f': f}))
            self.assertEqual(len(textos), 4)
            for k in (1, 2):
                acierto, fallo = textos[2 * (k - 1):2 * k]
                self.assertEqual(acierto.get_position()[0], k)
                self.assertEqual(fallo.get_position()[0], k)
                self.assertGreater(acierto.get_position()[1], fallo.get_position()[1])
                self.assertIn('EQa +7.60', acierto.get_text())
                self.assertIn('EQf -11.20', fallo.get_text())

    def test_none_por_instante_no_se_convierte_en_cero(self):
        _, textos = self.dibujar(*fixture(ta=(None, 0.), tf=None,
            uso={'a': 'ignorada', 'f': 'ignorada'}))
        self.assertIn('Ta -', textos[0].get_text())
        self.assertIn('Ta 0.00 (ignorada)', textos[2].get_text())

    def test_conserva_elementos_sin_barras_y_exporta(self):
        p, s = fixture(ta=(0., 0.), tf=(-12., -12.), uso={'a': 'ignorada', 'f': 'suelo'})
        posicion = PosicionResultado('compra', -1, None, Decimal('1.249'), .02,
            (CierreResultado(1, 'a', Decimal('1.251'), .02),))
        s = replace(s, posiciones=(posicion,))
        with tempfile.TemporaryDirectory() as temporal:
            destino = Path(temporal) / 'figura.png'
            fig, _ = self.dibujar(p, s, guardar_en=str(destino), titulo='Contrato visual')
            self.assertGreater(destino.stat().st_size, 1000)
        self.assertEqual(len(fig.axes), 3)
        self.assertEqual(fig._suptitle.get_text(), 'Contrato visual')
        self.assertTrue(fig.axes[1].get_visible())
        self.assertFalse(fig.axes[2].patches)
        leyenda = [t.get_text() for t in fig.axes[0].get_legend().texts]
        self.assertNotIn('Trayectoria', leyenda)
        self.assertIn('EQ acierto', leyenda)
        self.assertEqual(len(fig.axes[2].lines), 3)
        self.assertTrue(any('BN=' in t.get_text() for t in fig.axes[0].texts))

    def test_horizonte_largo_filas_legibles_y_separadas_de_curvas_y_panel(self):
        fig, textos = self.dibujar(*fixture(n=12, ta=(123456.78,) * 12,
            tf=(-123456.78,) * 12, uso={'a': 'ignorada', 'f': 'suelo'}))
        renderer = fig.canvas.get_renderer()
        cajas = [t.get_window_extent(renderer) for t in textos]
        for i, caja in enumerate(cajas):
            self.assertFalse(caja.overlaps(fig.axes[1].get_window_extent(renderer)))
            for otra in cajas[i + 1:]:
                self.assertFalse(caja.overlaps(otra))
        for linea in fig.axes[2].lines[:2]:
            xy = linea.get_transform().transform(linea.get_xydata())
            self.assertGreater(min(xy[:, 1]), max(c.y1 for c in cajas))

    def test_parametros_anteriores_y_validacion(self):
        p, s = fixture(n=1, ta=(0.,), tf=(-12.,))
        _, textos = self.dibujar(p, s, escenario_trayectoria='f')
        self.assertIn('>= Tf', textos[1].get_text())
        _, textos = self.dibujar(replace(p, uso_trayectorias={'f': 'ignorada'}), s,
                                escenario_trayectoria='f')
        self.assertIn('Tf -12.00 (ignorada)', textos[1].get_text())
        for kwargs in ({'escenario_trayectoria': 'x'}, {'tolerancia_equity': -1},
                       {'tolerancia_equity': float('nan')}):
            with self.assertRaises(ValueError):
                ForexDrawing().draw(p, s, mostrar=False, **kwargs)

    def test_precision_extrema_y_ausencia_de_solucion(self):
        p, s = fixture(n=1, ta=(0.,), eq_a=-1e-20, uso={'a': 'suelo'})
        _, textos = self.dibujar(p, s, tolerancia_equity=0)
        self.assertIn('-9.9999999999999995e-21 < Ta 0', textos[0].get_text())
        anteriores = plt.get_fignums()
        with self.assertRaisesRegex(ValueError, 'No hay solución'):
            ForexDrawing().draw(p, None, mostrar=False)
        self.assertEqual(anteriores, plt.get_fignums())

    def test_precios_coincidentes_no_superponen_etiquetas_de_ramas(self):
        p, s = fixture(n=1)
        p = replace(p, precios_fallo=p.precios_acierto)
        fig, _ = self.dibujar(p, s)
        renderer = fig.canvas.get_renderer()
        cajas = [t.get_window_extent(renderer) for t in fig.axes[0].texts]
        for i, caja in enumerate(cajas):
            for otra in cajas[i + 1:]:
                self.assertFalse(caja.overlaps(otra))


if __name__ == '__main__':
    unittest.main()
