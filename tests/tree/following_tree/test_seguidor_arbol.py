"""Pruebas de seguimiento con los generadores REALES del proyecto.

Ejecutar desde la raíz del proyecto:
    python -m unittest discover -s tests/tree/following_tree -p "test_*.py" -v
"""

import unittest
from decimal import Decimal

from common.price import Price
from tree.arbol import Arbol
from tree.nodo import Nodo
from tree.rama import Rama
from tree.datos_aciertos_fallos import DatosAciertosFallos
from tree.datos_multitrip import DatosMultitrip
from tree.generador_aciertos_fallos import GeneradorAciertosFallos
from tree.generador_multitrip import GeneradorMultitrip
from tree.following.comparador_precios import ComparadorPrecios
from tree.following.estado_seguimiento import EstadoSeguimiento
from tree.following.politica_aciertos_fallos import PoliticaAciertosFallos
from tree.following.politica_multitrip import PoliticaMultitrip
from tree.following.seguidor_arbol import SeguidorArbol


SPREAD = Decimal("0.00012")


def precio(bid: str) -> Price:
    b = Decimal(bid)
    return Price(b, b + SPREAD)


class TestSeguidorArbol(unittest.TestCase):
    def setUp(self):
        inicial = precio("1.25000")
        self.af = GeneradorAciertosFallos().generar(DatosAciertosFallos(
            inicial, (precio("1.25100"), precio("1.25200"), precio("1.25300"))))
        self.mt = GeneradorMultitrip().generar(DatosMultitrip(
            inicial, 2, Decimal("0.00100")))

    def test_antes_de_iniciar(self):
        seguidor = SeguidorArbol(PoliticaAciertosFallos())
        self.assertEqual(seguidor.estado, EstadoSeguimiento.NO_INICIADO)
        self.assertIsNone(seguidor.camino_recorrido)
        with self.assertRaises(RuntimeError):
            seguidor.avanzar(precio("1.25100"))

    def test_iniciar_en_raiz(self):
        seguidor = SeguidorArbol(PoliticaAciertosFallos())
        r = seguidor.iniciar(self.af)
        self.assertEqual(r.estado, EstadoSeguimiento.INICIAL)
        self.assertEqual(r.nodo_actual.id, "S00")
        self.assertIsNone(r.nodo_anterior)
        self.assertIsNone(r.rama)
        self.assertFalse(r.requiere_reoptimizacion)
        self.assertEqual(seguidor.camino_recorrido.ids, ("S00",))

    def test_aciertos_intermedios_y_ultimo_acierto(self):
        seguidor = SeguidorArbol(PoliticaAciertosFallos())
        seguidor.iniciar(self.af)
        for k in (1, 2, 3):
            r = seguidor.avanzar(precio(f"{Decimal('1.25000') + k * Decimal('0.00100'):.5f}"))
            self.assertEqual(r.nodo_actual.id, f"S{k}a")
            self.assertEqual(r.rama.etiqueta, "acierto")
            self.assertEqual(r.requiere_reoptimizacion, k == 3)
        self.assertEqual(r.estado, EstadoSeguimiento.TERMINADO)
        self.assertEqual(seguidor.camino_recorrido.ids, ("S00", "S1a", "S2a", "S3a"))
        with self.assertRaises(RuntimeError):
            seguidor.avanzar(precio("1.25400"))

    def test_fallo_primer_paso(self):
        s = SeguidorArbol(PoliticaAciertosFallos())
        s.iniciar(self.af)
        r = s.avanzar(precio("1.24900"))
        self.assertEqual(r.nodo_actual.id, "S1f")
        self.assertEqual(r.estado, EstadoSeguimiento.TERMINADO)
        self.assertTrue(r.requiere_reoptimizacion)

    def test_fallo_tras_acierto(self):
        s = SeguidorArbol(PoliticaAciertosFallos())
        s.iniciar(self.af)
        s.avanzar(precio("1.25100"))
        # P2f = 2 * 1.25100 - 1.25200 = 1.25000
        r = s.avanzar(precio("1.25000"))
        self.assertEqual(r.nodo_actual.id, "S2f")
        self.assertEqual(r.nodo_anterior.id, "S1a")
        self.assertTrue(r.requiere_reoptimizacion)

    def test_multitrip_4_circuitos_completos(self):
        circuitos = {
            "C0": (["1.25100", "1.25200"], "S21"),
            "C1": (["1.25100", "1.25000"], "S22_C1"),
            "C2": (["1.24900", "1.25000"], "S22_C2"),
            "C3": (["1.24900", "1.24800"], "S23"),
        }
        for codigo, (cotizaciones, hoja) in circuitos.items():
            with self.subTest(circuito=codigo):
                seguidor = SeguidorArbol(PoliticaMultitrip(False))
                seguidor.iniciar(self.mt)
                r1 = seguidor.avanzar(precio(cotizaciones[0]))
                self.assertFalse(r1.requiere_reoptimizacion)
                r2 = seguidor.avanzar(precio(cotizaciones[1]))
                self.assertEqual(r2.nodo_actual.id, hoja)
                self.assertEqual(r2.estado, EstadoSeguimiento.TERMINADO)
                self.assertTrue(r2.requiere_reoptimizacion)
                self.assertEqual(len(seguidor.camino_recorrido.nodos), 3)

    def test_historia_distingue_s22_c1_de_s22_c2(self):
        a = SeguidorArbol(PoliticaMultitrip(False))
        b = SeguidorArbol(PoliticaMultitrip(False))
        a.iniciar(self.mt)
        b.iniciar(self.mt)
        a.avanzar(precio("1.25100"))
        b.avanzar(precio("1.24900"))
        self.assertEqual(a.avanzar(precio("1.25000")).nodo_actual.id, "S22_C1")
        self.assertEqual(b.avanzar(precio("1.25000")).nodo_actual.id, "S22_C2")

    def test_no_saltar_entre_ramas_por_cotizacion(self):
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(self.mt)
        s.avanzar(precio("1.25100"))
        # P23 existe en el árbol, pero NO es sucesor de S11.
        r = s.avanzar(precio("1.24800"))
        self.assertEqual(r.estado, EstadoSeguimiento.DESVIACION)
        self.assertEqual(r.nodo_actual.id, "S11")
        self.assertIsNone(r.rama)
        self.assertTrue(r.requiere_reoptimizacion)
        self.assertEqual(s.camino_recorrido.ids, ("S00", "S11"))
        with self.assertRaises(RuntimeError):
            s.avanzar(precio("1.25000"))

    def test_multitrip_mpc_reoptimiza_al_llegar_a_s11(self):
        s = SeguidorArbol(PoliticaMultitrip())
        s.iniciar(self.mt)
        r = s.avanzar(precio("1.25100"))
        self.assertEqual(r.estado, EstadoSeguimiento.EN_CURSO)
        self.assertTrue(r.requiere_reoptimizacion)
        # La política informa, no reconstruye ni bloquea automáticamente.
        self.assertEqual(s.nodo_actual.id, "S11")

    def test_puede_reiniciarse_tras_terminar_o_desviarse(self):
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(self.mt)
        s.avanzar(precio("1.26000"))
        self.assertEqual(s.estado, EstadoSeguimiento.DESVIACION)
        r = s.iniciar(self.mt)
        self.assertEqual(r.estado, EstadoSeguimiento.INICIAL)
        self.assertEqual(s.camino_recorrido.ids, ("S00",))

    def test_cotizaciones_decimales_distintas_instancias(self):
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(self.mt)
        real = Price(Decimal("1.25100"), Decimal("1.25112"))
        self.assertEqual(s.avanzar(real).nodo_actual.id, "S11")

    def test_tolerancia_opcional_del_comparador(self):
        s = SeguidorArbol(PoliticaMultitrip(False), ComparadorPrecios(Decimal("0.00001")))
        s.iniciar(self.mt)
        self.assertEqual(s.avanzar(precio("1.25101")).nodo_actual.id, "S11")

    def test_coincidencias_ambiguas_se_rechazan(self):
        p0 = precio("1.25000")
        raiz = Nodo("S00", 0, "P00", p0)
        arbol = Arbol(raiz)
        a = Nodo("a", 1, "Pa", precio("1.25100"))
        b = Nodo("b", 1, "Pb", precio("1.25100"))
        arbol.agregar_nodo(a)
        arbol.agregar_nodo(b)
        arbol.agregar_rama(Rama("S00", "a", "sube"))
        arbol.agregar_rama(Rama("S00", "b", "sube"))
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(arbol)
        with self.assertRaisesRegex(ValueError, "ambiguo"):
            s.avanzar(precio("1.25100"))
        self.assertEqual(s.estado, EstadoSeguimiento.INICIAL)

    def test_error_no_modifica_estado_si_hijo_carece_de_precio(self):
        arbol = Arbol(Nodo("r", 0, "P0", precio("1.25000")))
        arbol.agregar_nodo(Nodo("h", 1, "P1", None))
        arbol.agregar_rama(Rama("r", "h", "sube"))
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(arbol)
        with self.assertRaisesRegex(ValueError, "sin cotización"):
            s.avanzar(precio("1.25100"))
        self.assertEqual(s.estado, EstadoSeguimiento.INICIAL)

    def test_estado_no_modificado_ante_tipo_incorrecto(self):
        s = SeguidorArbol(PoliticaMultitrip(False))
        s.iniciar(self.mt)
        with self.assertRaises(TypeError):
            s.avanzar("1.25100")
        self.assertEqual(s.estado, EstadoSeguimiento.INICIAL)

    def test_instalacion_de_arbol_de_un_solo_nodo(self):
        a = Arbol(Nodo("r", 0, "P0", precio("1.25000")))
        s = SeguidorArbol(PoliticaMultitrip())
        r = s.iniciar(a)
        self.assertEqual(r.estado, EstadoSeguimiento.TERMINADO)
        self.assertTrue(r.requiere_reoptimizacion)

    def test_tipos_constructor(self):
        with self.assertRaises(TypeError):
            SeguidorArbol(object())
        with self.assertRaises(TypeError):
            SeguidorArbol(PoliticaMultitrip(), object())


if __name__ == "__main__":
    unittest.main()
