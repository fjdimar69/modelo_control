"""Pruebas de las estructuras base. Ejecutar desde la raíz del proyecto:

    python -m unittest discover -s tests/tree -p test_arbol.py -v

No requieren OR-Tools, Market ni el módulo Price concreto del proyecto.
"""

import unittest
from dataclasses import dataclass
from decimal import Decimal

from tree.arbol import Arbol
from tree.camino import Camino
from tree.nodo import Nodo
from tree.rama import Rama


@dataclass(frozen=True)
class PrecioPrueba:
    """Sustituto mínimo de common.price.Price solo para estas pruebas."""
    bid: Decimal
    ask: Decimal


def precio(bid: str) -> PrecioPrueba:
    b = Decimal(bid)
    return PrecioPrueba(bid=b, ask=b + Decimal("0.00012"))


def crear_arbol_aciertos_fallos() -> Arbol:
    """Ejemplo del DOCX: 6 instantes, 11 nodos, 6 caminos terminales."""
    arbol = Arbol(Nodo("S00", 0, "P00", precio("1.25000")), "Aciertos/fallos")
    anterior_acierto = "S00"
    for k in range(1, 6):
        # No inventamos cotizaciones para los precios que el DOCX no especifica.
        acierto = Nodo(f"S{k}a", k, f"P{k}a")
        fallo = Nodo(f"S{k}f", k, f"P{k}f")
        arbol.agregar_nodo(acierto)
        arbol.agregar_nodo(fallo)
        arbol.agregar_rama(Rama(anterior_acierto, acierto.id, "acierto"))
        arbol.agregar_rama(Rama(anterior_acierto, fallo.id, "fallo"))
        anterior_acierto = acierto.id
    return arbol


def crear_arbol_multitrip() -> Arbol:
    """Ejemplo H=2: 4 circuitos y 6 precios, con 7 estados de decisión."""
    arbol = Arbol(Nodo("S00", 0, "P00", precio("1.25000")), "Multitrip H=2")
    # Los dos S22 tienen idéntica cotización, pero historiales distintos.
    p22 = precio("1.25000")
    estados = [
        Nodo("S11", 1, "P11", precio("1.25100")),
        Nodo("S12", 1, "P12", precio("1.24900")),
        Nodo("S21", 2, "P21", precio("1.25200")),
        Nodo("S22_C1", 2, "P22", p22),
        Nodo("S22_C2", 2, "P22", p22),
        Nodo("S23", 2, "P23", precio("1.24800")),
    ]
    for estado in estados:
        arbol.agregar_nodo(estado)

    # Probabilidades de circuito C0,C1,C2,C3 = 0.40,0.30,0.20,0.10.
    # Las ramas contienen probabilidades CONDICIONALES.
    arbol.agregar_rama(Rama("S00", "S11", "sube", Decimal("0.70")))
    arbol.agregar_rama(Rama("S00", "S12", "baja", Decimal("0.30")))
    arbol.agregar_rama(Rama("S11", "S21", "sube", Decimal("0.40") / Decimal("0.70")))
    arbol.agregar_rama(Rama("S11", "S22_C1", "baja", Decimal("0.30") / Decimal("0.70")))
    arbol.agregar_rama(Rama("S12", "S22_C2", "sube", Decimal("0.20") / Decimal("0.30")))
    arbol.agregar_rama(Rama("S12", "S23", "baja", Decimal("0.10") / Decimal("0.30")))
    return arbol


class TestArbolGenerico(unittest.TestCase):
    def test_aciertos_fallos_numero_de_nodos_y_caminos(self):
        arbol = crear_arbol_aciertos_fallos()
        arbol.validar()
        self.assertEqual(len(arbol.nodos), 11)
        self.assertEqual(len(arbol.ramas), 10)
        self.assertEqual(len(arbol.caminos_terminales()), 6)
        self.assertEqual(
            {c.ids for c in arbol.caminos_terminales()},
            {
                ("S00", "S1f"),
                ("S00", "S1a", "S2f"),
                ("S00", "S1a", "S2a", "S3f"),
                ("S00", "S1a", "S2a", "S3a", "S4f"),
                ("S00", "S1a", "S2a", "S3a", "S4a", "S5f"),
                ("S00", "S1a", "S2a", "S3a", "S4a", "S5a"),
            },
        )

    def test_multitrip_numero_de_estados_precios_y_circuitos(self):
        arbol = crear_arbol_multitrip()
        self.assertEqual(len(arbol.nodos), 7)
        self.assertEqual(len({n.nombre_precio for n in arbol.nodos}), 6)
        self.assertEqual(len(arbol.caminos_terminales()), 4)
        self.assertEqual(
            {c.ids for c in arbol.caminos_terminales()},
            {
                ("S00", "S11", "S21"),
                ("S00", "S11", "S22_C1"),
                ("S00", "S12", "S22_C2"),
                ("S00", "S12", "S23"),
            },
        )

    def test_mismo_precio_no_implica_mismo_estado(self):
        arbol = crear_arbol_multitrip()
        coincidentes = arbol.buscar_por_precio("P22")
        self.assertEqual({n.id for n in coincidentes}, {"S22_C1", "S22_C2"})
        self.assertEqual(coincidentes[0].precio, coincidentes[1].precio)
        self.assertNotEqual(
            arbol.camino_hasta("S22_C1").ids,
            arbol.camino_hasta("S22_C2").ids,
        )

    def test_probabilidades_circuitos(self):
        arbol = crear_arbol_multitrip()
        prob_por_hoja = {c.destino.id: c.probabilidad for c in arbol.caminos_terminales()}
        for hoja, prob in {
            "S21": "0.40", "S22_C1": "0.30", "S22_C2": "0.20", "S23": "0.10"
        }.items():
            self.assertAlmostEqual(float(prob_por_hoja[hoja]), float(prob), places=12)
        self.assertAlmostEqual(float(sum(prob_por_hoja.values())), 1.0, places=12)

    def test_camino_parcial_y_consulta_padre_hijos(self):
        arbol = crear_arbol_multitrip()
        self.assertEqual(arbol.camino_hasta("S11").ids, ("S00", "S11"))
        self.assertEqual(arbol.padre("S22_C2").id, "S12")
        self.assertIsNone(arbol.padre("S00"))
        self.assertEqual({n.id for n in arbol.hijos("S12")}, {"S22_C2", "S23"})

    def test_raiz_aislada_tiene_un_camino(self):
        arbol = Arbol(Nodo("S0", 0, "P0"))
        caminos = arbol.caminos_terminales()
        self.assertEqual(len(caminos), 1)
        self.assertEqual(caminos[0].ids, ("S0",))
        self.assertEqual(caminos[0].probabilidad, Decimal(1))

    def test_no_permitir_dos_padres_mismo_estado(self):
        arbol = crear_arbol_multitrip()
        with self.assertRaisesRegex(ValueError, "ya tiene padre"):
            arbol.agregar_rama(Rama("S12", "S22_C1", "incorrecta"))

    def test_no_permitir_nodo_duplicado(self):
        arbol = Arbol(Nodo("S00", 0, "P00"))
        with self.assertRaisesRegex(ValueError, "ya existe"):
            arbol.agregar_nodo(Nodo("S00", 1, "P11"))

    def test_no_permitir_rama_hacia_atras(self):
        arbol = Arbol(Nodo("S00", 0, "P00"))
        arbol.agregar_nodo(Nodo("S11", 1, "P11"))
        arbol.agregar_nodo(Nodo("S12", 1, "P12"))
        with self.assertRaisesRegex(ValueError, "aumentar"):
            arbol.agregar_rama(Rama("S11", "S12"))

    def test_no_aceptar_nodos_desconectados(self):
        arbol = Arbol(Nodo("S00", 0, "P00"))
        arbol.agregar_nodo(Nodo("S11", 1, "P11"))
        with self.assertRaisesRegex(ValueError, "incompleto"):
            arbol.caminos_terminales()
        with self.assertRaisesRegex(ValueError, "no está conectado"):
            arbol.camino_hasta("S11")

    def test_rama_probabilidad_invalida(self):
        with self.assertRaises(ValueError):
            Rama("S00", "S11", probabilidad_condicional=Decimal("1.1"))
        with self.assertRaises(ValueError):
            Rama("S00", "S11", probabilidad_condicional=Decimal("NaN"))

    def test_probabilidad_indefinida_es_none(self):
        arbol = crear_arbol_aciertos_fallos()
        self.assertTrue(all(c.probabilidad is None for c in arbol.caminos_terminales()))

    def test_camino_inconsistente_se_rechaza(self):
        n0, n1 = Nodo("a", 0, "P0"), Nodo("b", 1, "P1")
        with self.assertRaises(ValueError):
            Camino((n0, n1), (Rama("a", "c"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
