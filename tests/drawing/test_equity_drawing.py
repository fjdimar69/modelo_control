"""Contrato de snapshots absolutos y huecos aprobado para SPEC-011B."""
import math
import unittest
from decimal import Decimal as D
from unittest.mock import patch

import matplotlib.pyplot as plt
from market import Price
from mcpa.estado import EstadoControlador
from drawing.equity_drawing import EquityDrawing


def state(**kwargs):
    return EstadoControlador(10, Price(D('1.25'), D('1.25012')), [], **kwargs)


class TestEquityDrawing(unittest.TestCase):
    def tearDown(self):
        plt.close('all')

    def test_absolute_bn_logical_indices_and_missing_values(self):
        a = state(eq_despues_operar=7, pl_despues_operar=2,
                  bn_acumulado_despues=5, bn_al_cerrar=D(0), fase='ejecutado')
        b = state(fase='error')
        c = state(eq_despues_operar=9, pl_despues_operar=1,
                  bn_acumulado_despues=8, fase='sin_solucion')
        with patch.object(plt, 'show', side_effect=AssertionError('GUI')):
            fig = EquityDrawing().draw_evolucion([a, b, None, c], mostrar=False, indices=[0, 1, 2, 3])
        ax = fig.axes[0]
        self.assertEqual(list(ax.lines[0].get_xdata()), [0, 1, 2, 3])
        self.assertEqual(ax.patches[0].get_height(), 5)
        self.assertTrue(math.isnan(ax.patches[1].get_height()))
        self.assertTrue(math.isnan(ax.lines[0].get_ydata()[2]))
        self.assertEqual(ax.patches[3].get_height(), 8)
        self.assertEqual([t.get_text() for t in ax.texts], ['error', 'No ejecutado', 'sin_solucion'])

    def test_legacy_call_preserves_physical_indices_and_closed_bn(self):
        a = state(eq_despues_operar=3, pl_despues_operar=1, bn_al_cerrar=D(2))
        b = state(eq_despues_operar=4, pl_despues_operar=1, bn_al_cerrar=D(1))
        b.instante = 11
        fig = EquityDrawing().draw_evolucion([a, b], False)
        self.assertEqual(list(fig.axes[0].lines[0].get_xdata()), [10, 11])
        self.assertEqual([p.get_height() for p in fig.axes[0].patches], [2, 3])

    def test_invalid_indices_rejected_before_drawing(self):
        with self.assertRaises(ValueError):
            EquityDrawing().draw_evolucion([None], False, indices=[])
