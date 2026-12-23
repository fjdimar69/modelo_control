"""Pruebas para ComparadorPrecios (sin dependencias de la GUI)."""

import unittest
from decimal import Decimal

from common.price import Price
from tree.following.comparador_precios import ComparadorPrecios


def precio(bid: str, ask: str) -> Price:
    return Price(Decimal(bid), Decimal(ask))


class TestComparadorPrecios(unittest.TestCase):
    def test_coincidencia_exacta_con_instancias_distintas(self):
        a = precio("1.25000", "1.25012")
        b = precio("1.25000", "1.25012")
        self.assertIsNot(a, b)
        self.assertTrue(ComparadorPrecios().coinciden(a, b))

    def test_se_comparan_bid_y_ask(self):
        c = ComparadorPrecios()
        a = precio("1.25000", "1.25012")
        self.assertFalse(c.coinciden(a, precio("1.25001", "1.25012")))
        self.assertFalse(c.coinciden(a, precio("1.25000", "1.25013")))

    def test_tolerancia_decimal_en_unidades_de_precio(self):
        c = ComparadorPrecios(Decimal("0.00002"))
        a = precio("1.25000", "1.25012")
        self.assertTrue(c.coinciden(a, precio("1.25002", "1.25010")))
        self.assertFalse(c.coinciden(a, precio("1.25003", "1.25012")))

    def test_tolerancia_invalida(self):
        with self.assertRaises(TypeError):
            ComparadorPrecios(0.00001)
        with self.assertRaises(ValueError):
            ComparadorPrecios(Decimal("-0.00001"))
        with self.assertRaises(ValueError):
            ComparadorPrecios(Decimal("NaN"))

    def test_precio_tipo_incorrecto(self):
        with self.assertRaises(TypeError):
            ComparadorPrecios().coinciden(precio("1.25000", "1.25012"), "1.25000")

    def test_precio_con_float_se_rechaza(self):
        # Price del proyecto no valida en su constructor, el comparador sí.
        with self.assertRaises(ValueError):
            ComparadorPrecios().coinciden(Price(1.25, 1.251), precio("1.25000", "1.25012"))


if __name__ == "__main__":
    unittest.main()
