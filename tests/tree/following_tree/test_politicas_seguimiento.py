"""Pruebas de las dos implementaciones de PoliticaSeguimiento."""

import unittest
from decimal import Decimal

from common.price import Price
from tree.datos_aciertos_fallos import DatosAciertosFallos
from tree.datos_multitrip import DatosMultitrip
from tree.generador_aciertos_fallos import GeneradorAciertosFallos
from tree.generador_multitrip import GeneradorMultitrip
from tree.following.politica_aciertos_fallos import PoliticaAciertosFallos
from tree.following.politica_multitrip import PoliticaMultitrip


def precio(bid: str) -> Price:
    b = Decimal(bid)
    return Price(b, b + Decimal("0.00012"))


class TestPoliticasSeguimiento(unittest.TestCase):
    def setUp(self):
        self.af = GeneradorAciertosFallos().generar(DatosAciertosFallos(
            precio("1.25000"), (precio("1.25100"), precio("1.25200"))))
        self.mt = GeneradorMultitrip().generar(DatosMultitrip(
            precio("1.25000"), 2, Decimal("0.00100")))

    def _rama(self, arbol, id_nodo):
        return arbol.camino_hasta(id_nodo).ramas[-1]

    def test_acierto_intermedio_no_pide_optimizar(self):
        n = self.af.obtener_nodo("S1a")
        self.assertFalse(PoliticaAciertosFallos().requiere_reoptimizacion(
            self.af, self._rama(self.af, n.id), n))

    def test_fallo_pide_optimizar(self):
        n = self.af.obtener_nodo("S1f")
        self.assertTrue(PoliticaAciertosFallos().requiere_reoptimizacion(
            self.af, self._rama(self.af, n.id), n))

    def test_ultimo_acierto_pide_optimizar(self):
        n = self.af.obtener_nodo("S2a")
        self.assertTrue(PoliticaAciertosFallos().requiere_reoptimizacion(
            self.af, self._rama(self.af, n.id), n))

    def test_multitrip_mpc_reoptimiza_al_primer_paso(self):
        n = self.mt.obtener_nodo("S11")
        self.assertTrue(PoliticaMultitrip().requiere_reoptimizacion(
            self.mt, self._rama(self.mt, n.id), n))

    def test_multitrip_hasta_hoja_no_reoptimiza_en_intermedio(self):
        n = self.mt.obtener_nodo("S11")
        self.assertFalse(PoliticaMultitrip(False).requiere_reoptimizacion(
            self.mt, self._rama(self.mt, n.id), n))

    def test_multitrip_hasta_hoja_reoptimiza_en_hoja(self):
        n = self.mt.obtener_nodo("S21")
        self.assertTrue(PoliticaMultitrip(False).requiere_reoptimizacion(
            self.mt, self._rama(self.mt, n.id), n))

    def test_parametros_y_rama_incorrectos(self):
        with self.assertRaises(TypeError):
            PoliticaMultitrip("no")
        n = self.mt.obtener_nodo("S11")
        with self.assertRaises(ValueError):
            PoliticaAciertosFallos().requiere_reoptimizacion(self.mt, self._rama(self.mt, n.id), n)


if __name__ == "__main__":
    unittest.main()
