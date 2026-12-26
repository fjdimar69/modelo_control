"""E-T05: fixtures ilustrativos, nunca resultados de una campaña del solver."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal as D
import math
import unittest
from unittest.mock import patch

import matplotlib.pyplot as plt

from drawing.profit_target_drawing import ProfitTargetDrawing
from market.market import MagnitudesMarket
from tracking.contracts import (Action, CycleState, Event, MarketSnapshot, Observation,
    PhaseRecord, ThresholdCheck, TrackingDecision, TrackingRecord)


def fixture_records():
    """Ejemplo E-04: C0 ref0/U4; cierre y nuevo C1 ref4 en el mismo i=3."""
    c0, c1 = CycleState('fixture:C0', 10, 0, D(0)), CycleState('fixture:C1', 13, 3, D(4))
    config = (('policy', ('tracking.profit_target_tracking.ProfitTargetTracking',
                         (('U', D(4)), ('unidad', 'puntos_lote')))),)
    def snap(value):
        value = D(value)
        return MarketSnapshot(MagnitudesMarket(0, float(value), float(value)),
                              value, (), (), value)
    records = []
    for i, (pre, post, event, action) in enumerate((
            ('0', '-.12', Event.START, Action.START_PLAN),
            ('-1.12', '-1.24', Event.FAILURE, Action.REOPTIMIZE),
            ('3.90', '3.90', Event.SUCCESS, Action.EXECUTE_NODE),
            ('4.00', '3.88', Event.SUCCESS, Action.CLOSE_AND_RESTART))):
        before, after = snap(pre), snap(post)
        records.append(TrackingRecord('fixture', 10+i, i, datetime(2026, 12, 24, 8, i),
            None, (), before, after, Observation(event, i),
            TrackingDecision(action, 'fixture ilustrativo'), None if i == 0 else c0,
            c1 if i == 3 else c0, None, None,
            (PhaseRecord('liquidado', c0.id, None, i, snap('4')),
             PhaseRecord('referencia_ciclo', c1.id, None, 0, snap('4'))) if i == 3 else (),
            (), (), ThresholdCheck(D(0), D(4), D(4), D(pre)) if i >= 2 else None,
            config))
    return records


class TestProfitTargetDrawing(unittest.TestCase):
    def tearDown(self):
        plt.close('all')

    def test_e_t05_referencias_constantes_y_fases_mismo_i(self):
        records = fixture_records()
        with patch('matplotlib.pyplot.show') as show:
            fig = ProfitTargetDrawing().draw(records, mostrar=False)
        show.assert_not_called()
        ax = fig.axes[0]
        self.assertEqual(list(ax.lines[0].get_xdata()), [0, 1, 2, 3])
        self.assertEqual(list(ax.lines[0].get_ydata()), [0, -1.12, 3.9, 4])
        self.assertEqual(list(ax.lines[1].get_ydata()), [-.12, -1.24, 3.9, 3.88])
        segments = [s.tolist() for collection in ax.collections if hasattr(collection, 'get_segments')
                    for s in collection.get_segments()]
        for expected in ([[0, 0], [3, 0]], [[0, 4], [3, 4]],
                         [[3, 4], [3, 4]], [[3, 8], [3, 8]]):
            self.assertIn(expected, segments)
        text = '\n'.join(t.get_text() for t in ax.texts)
        self.assertIn('C0 · terminado', text)
        self.assertIn('C1 · abierto al finalizar', text)
        self.assertIn('LIQUIDADO', text)
        self.assertEqual(text.count('U comprobado'), 2)

    def test_e_t05_fallo_por_encima_de_u_sin_comprobacion(self):
        records = fixture_records()[:2]
        snap = replace(records[1].antes, eq_real=D(5))
        records[1] = replace(records[1], antes=snap, despues=snap)
        fig = ProfitTargetDrawing().draw(records, mostrar=False)
        text = '\n'.join(t.get_text() for t in fig.axes[0].texts)
        self.assertIn('Fallo · sin comprobar U', text)
        self.assertNotIn('U comprobado', text)
        self.assertNotIn('LIQUIDADO', text)
        self.assertIn('abierto al finalizar', text)

    def test_e_t05_06_ausencias_no_son_ceros(self):
        records = fixture_records()[:3]
        records[1] = None
        records[2] = replace(records[2], antes=replace(records[2].antes, eq_real=None),
                             error='fixture: falta valoración')
        ax = ProfitTargetDrawing().draw(records, indices=[0, 1, 2], mostrar=False).axes[0]
        self.assertTrue(math.isnan(ax.lines[0].get_ydata()[1]))
        self.assertTrue(math.isnan(ax.lines[0].get_ydata()[2]))
        self.assertIn('Sin registro', [t.get_text() for t in ax.texts])
        self.assertIn('ERROR: datos parciales', [t.get_text() for t in ax.texts])

    def test_e_t05_configuracion_incompatible_rechazada(self):
        with self.assertRaises(ValueError):
            ProfitTargetDrawing().draw([], mostrar=False)
        records = fixture_records()
        with self.assertRaises(ValueError):
            ProfitTargetDrawing().draw(records, indices=[0], mostrar=False)
        records[1] = replace(records[1], configuracion=(('policy', ('otra', (('U', D(8)),))),))
        with self.assertRaises(ValueError):
            ProfitTargetDrawing().draw(records, mostrar=False)

    def test_e_t05_reinicios_consecutivos_etiquetas_legibles(self):
        template = fixture_records()
        records = []
        u = D('.88')
        config = (('policy', ('tracking.profit_target_tracking.ProfitTargetTracking', (('U', u),))),)
        for i in range(7):
            cycle = CycleState(f'fixture:C{i}', 10+i, i, i*u)
            old = None if i == 0 else CycleState(f'fixture:C{i-1}', 9+i, i-1, (i-1)*u)
            base = template[0] if i == 0 else template[3]
            before = replace(base.antes, eq_real=i*u)
            after = replace(base.despues, eq_real=i*u-D('.12'))
            records.append(replace(base, i=10+i, indice_logico=i, antes=before, despues=after,
                ciclo_antes=old, ciclo_despues=cycle, configuracion=config,
                comprobacion_umbral=None if i == 0 else ThresholdCheck((i-1)*u, u, i*u, u)))
        fig = ProfitTargetDrawing().draw(records, mostrar=False)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        goals = [t for t in fig.axes[0].texts if 'objetivo=' in t.get_text()]
        events = [t for t in fig.axes[0].texts if 'U comprobado' in t.get_text()]
        for goal in goals:
            for event in events:
                # Sólo el texto, no la flecha que apunta al dato observado.
                self.assertFalse(goal.get_window_extent(renderer).overlaps(
                    event.get_bbox_patch().get_window_extent(renderer) if event.get_bbox_patch()
                    else event._get_layout(renderer)[0].translated(
                        *event.get_transform().transform(event.get_position()))))


if __name__ == '__main__':
    unittest.main()
