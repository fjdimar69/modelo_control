"""Captura del solver nominal sin alterar su formulación ni su retorno."""

from decimal import Decimal as D
import unittest
from unittest.mock import patch

from common import Price
from lp_model import DifferencesSolver, EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from ortools.linear_solver import pywraplp


class TestDiagnosticoSolver(unittest.TestCase):
    def modelo(self):
        def p(bid):
            bid = D(bid)
            return Price(bid, bid+D('.00012'))
        s = DifferencesSolver(D('.00012'), EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.SUMA))
        s.set_precio_inicial(p('1.25000'))
        s.set_precios([p('1.25100')], [p('1.24900')])
        return s

    def test_status_y_problema_tambien_en_infactible(self):
        s = self.modelo()
        self.assertIsNone(s.ultimo_status)
        self.assertIsNone(s.ultimo_problema)
        p, r = s.solve(None, [-1.12], bn_acumulado=.3)
        self.assertIs(s.ultimo_problema, p)
        self.assertEqual(s.ultimo_status, pywraplp.Solver.OPTIMAL)
        self.assertAlmostEqual(r.eq0, .18, delta=1e-6)
        with patch.object(s, '_construir_resultado', side_effect=AssertionError('No hay valores')):
            self.assertIsNone(s.solve(None, [10000.]))
        self.assertEqual(s.ultimo_status, pywraplp.Solver.INFEASIBLE)
        self.assertEqual(s.ultimo_problema.trayectoria_fallo, (10000.,))

    def test_error_no_reutiliza_diagnostico_anterior(self):
        s = self.modelo()
        s.solve(None, [-1.12])
        with self.assertRaises(ValueError):
            s.solve(None, [])
        self.assertIsNone(s.ultimo_status)
        self.assertIsNone(s.ultimo_problema)
