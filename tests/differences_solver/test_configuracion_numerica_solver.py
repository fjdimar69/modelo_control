"""Regresión de la incidencia numérica de SPEC-006A descubierta en SPEC-006B."""

from decimal import Decimal as D
from itertools import product
import unittest
from unittest.mock import patch

from ortools.linear_solver import linear_solver_pb2, pywraplp

from auditoria_soluciones import comprobar_contabilidad
from lp_model import EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity
from test_equivalencia_modelos import (
    MODELOS, SPREAD, TOL, LOT_TOL, configurar, posiciones, precio,
    resolver_observando,
)


class TestConfiguracionNumericaSolver(unittest.TestCase):
    def test_caso_minimo_con_oraculo_decimal(self):
        # Enumeración completa de compras/ventas .00..10 en la raíz.
        # Sin previas y N=1, las hojas cierran toda la cantidad abierta.
        candidatos = []
        for i, j in product(range(11), repeat=2):
            compra, venta = D(i) / 100, D(j) / 100
            eq_a = 88 * compra - 112 * venta
            eq_f = -112 * compra + 88 * venta
            if eq_f >= D('-5.6'):
                candidatos.append((eq_a, compra, venta))
        mejor = max(v[0] for v in candidatos)
        optimos = {(c, v) for eq, c, v in candidatos if eq == mejor}
        self.assertEqual(mejor, D('4.4'))
        self.assertEqual(optimos, {(D('.05'), D(0))})

        for clase, modo in product(MODELOS, ObjetivoEquity):
            with self.subTest(modelo=clase.__name__, modo=modo):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo))
                r = resolver_observando(modelo, tf=[-5.6])
                eq = comprobar_contabilidad(self, modelo, r, 0)
                self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), float(mejor), delta=TOL)
                self.assertAlmostEqual(r['ctx'].C0.var.solution_value(), .05, delta=LOT_TOL)
                self.assertAlmostEqual(r['ctx'].V0.var.solution_value(), 0, delta=LOT_TOL)
                self.assertAlmostEqual(eq[1, 'f'], -5.6, delta=TOL)

    def test_configuracion_rechazada_falla_antes_de_resolver(self):
        # Simula una instalación que no admite los parámetros solicitados.
        # Debe informar del error, sin continuar con los valores por defecto.
        for clase in MODELOS:
            with self.subTest(modelo=clase.__name__):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.FINAL))
                with patch.object(pywraplp.Solver, 'SetSolverSpecificParametersAsString', return_value=False):
                    with patch.object(pywraplp.Solver, 'Solve') as resolver:
                        with self.assertRaisesRegex(RuntimeError, 'configuraci.*SCIP'):
                            modelo.solve([], [-5.6])
                        resolver.assert_not_called()

    def test_otro_backend_no_recibe_parametros_scip(self):
        if not pywraplp.Solver.SupportsProblemType(pywraplp.Solver.CBC_MIXED_INTEGER_PROGRAMMING):
            self.skipTest('CBC no está disponible en esta instalación de OR-Tools.')
        for clase in MODELOS:
            with self.subTest(modelo=clase.__name__):
                modelo = clase(SPREAD, EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.FINAL),
                               solver_name='CBC')
                modelo.set_precio_inicial(precio('1.25000'))
                modelo.set_precios([precio('1.25100')], [precio('1.24900')])
                with patch.object(pywraplp.Solver, 'SetSolverSpecificParametersAsString') as configurar_scip:
                    r = resolver_observando(modelo, tf=[-5.6])
                    configurar_scip.assert_not_called()
                comprobar_contabilidad(self, modelo, r, 0)
                self.assertAlmostEqual(r['ctx'].lp.Objective().Value(), 4.4, delta=TOL)

    def test_configuracion_conserva_el_modelo_matematico(self):
        for clase, modo, previas in product(MODELOS, ObjetivoEquity, (False, True)):
            with self.subTest(modelo=clase.__name__, modo=modo, previas=previas):
                protos = []
                for aplicar_configuracion in (False, True):
                    modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(modo), n=2,
                                        previas=posiciones(('.01', '.01')) if previas else [])
                    if aplicar_configuracion:
                        ctx = modelo._build_model(.30, False)
                    else:
                        # Solo se omite la configuración del backend: no se
                        # sustituyen variables, restricciones ni estrategia.
                        with patch.object(pywraplp.Solver, 'SetSolverSpecificParametersAsString', return_value=True):
                            ctx = modelo._build_model(.30, False)
                    modelo._estrategia.aplicar(ctx.lp, ctx.EQ, ctx.N, [], [-5.6, -2.24], previas)
                    proto = linear_solver_pb2.MPModelProto()
                    ctx.lp.ExportModelToProto(proto)
                    protos.append(proto)
                self.assertEqual(protos[0], protos[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
