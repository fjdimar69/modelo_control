"""Pruebas Fase 2. Desde la raíz del proyecto:

    python -m unittest discover -s tests -p "test_generadores_arbol.py" -v
"""

import os
import unittest
from pathlib import Path

import matplotlib
matplotlib.use("TkAgg")

import matplotlib.pyplot as plt
from drawing.arbol_drawing import ArbolDrawing
from dataclasses import dataclass
from decimal import Decimal

from tree.datos_aciertos_fallos import DatosAciertosFallos
from tree.datos_multitrip import DatosMultitrip
from tree.generador_aciertos_fallos import GeneradorAciertosFallos
from tree.generador_multitrip import GeneradorMultitrip
from common.price import Price
from tree.servicio_generacion_arbol import ServicioGeneracionArbol


SPREAD = Decimal("0.00012")


def precio(bid: str, spread: Decimal = SPREAD) -> Price:
    b = Decimal(bid)
    return Price(bid=b, ask=b + spread)


class TestGeneradorAciertosFallos(unittest.TestCase):
    def setUp(self):
        self.inicial = precio("1.25000")
        self.aciertos = [precio(f"{Decimal('1.25000') + i * Decimal('0.00100'):.5f}")
                         for i in range(1, 6)]
        self.generador = GeneradorAciertosFallos()

    def _arbol(self):
        return self.generador.generar(DatosAciertosFallos(self.inicial, self.aciertos))

    def test_cinco_movimientos_son_11_nodos_6_caminos(self):
        arbol = self._arbol()
        self.assertEqual(len(arbol.nodos), 11)
        self.assertEqual(len(arbol.ramas), 10)
        self.assertEqual(len(arbol.caminos_terminales()), 6)
        self.assertEqual(
            [c.destino.id for c in arbol.caminos_terminales()],
            ["S1f", "S2f", "S3f", "S4f", "S5f", "S5a"],
        )

    def test_simetria_fallo_respecto_al_acierto_previo(self):
        arbol = self._arbol()
        prev = self.inicial.bid
        for k, precio_acierto in enumerate(self.aciertos, 1):
            pf = arbol.obtener_nodo(f"S{k}f").precio
            self.assertEqual(pf.bid, 2 * prev - precio_acierto.bid)
            self.assertEqual(pf.ask, pf.bid + SPREAD)
            prev = precio_acierto.bid

    def test_previsiones_de_acierto_se_conservan(self):
        arbol = self._arbol()
        for k, p in enumerate(self.aciertos, 1):
            self.assertIs(arbol.obtener_nodo(f"S{k}a").precio, p)
        self.assertIs(arbol.raiz.precio, self.inicial)

    def test_nodos_de_fallo_son_terminales(self):
        arbol = self._arbol()
        for k in range(1, 6):
            self.assertEqual(arbol.hijos(f"S{k}f"), ())
            padre = "S00" if k == 1 else f"S{k-1}a"
            self.assertEqual(arbol.padre(f"S{k}f").id, padre)
            self.assertEqual(arbol.padre(f"S{k}a").id, padre)

    def test_spread_de_fallo_se_obtiene_de_precio_inicial(self):
        # Los aciertos se respetan como llegan, aun si su spread fuera diferente.
        inicial = precio("1.25000", Decimal("0.00015"))
        acierto = precio("1.25100", Decimal("0.00020"))
        arbol = self.generador.generar(DatosAciertosFallos(inicial, (acierto,)))
        pf = arbol.obtener_nodo("S1f").precio
        self.assertEqual(pf.ask - pf.bid, Decimal("0.00015"))
        self.assertIs(arbol.obtener_nodo("S1a").precio, acierto)

    def test_probabilidad_no_se_inventa(self):
        self.assertTrue(all(c.probabilidad is None for c in self._arbol().caminos_terminales()))

    def test_datos_deben_ser_correctos(self):
        with self.assertRaises(ValueError):
            DatosAciertosFallos(self.inicial, ())
        with self.assertRaises(TypeError):
            DatosAciertosFallos(self.inicial, ("1.25100",))
        with self.assertRaises(TypeError):
            self.generador.generar(DatosMultitrip(self.inicial, 2, Decimal("0.00100")))


class TestGeneradorMultitrip(unittest.TestCase):
    def setUp(self):
        self.inicial = precio("1.25000")
        self.generador = GeneradorMultitrip()

    def _arbol(self, h=2, inc="0.00100"):
        return self.generador.generar(DatosMultitrip(self.inicial, h, Decimal(inc)))

    def test_h2_seis_precios_siete_estados_cuatro_caminos(self):
        arbol = self._arbol()
        self.assertEqual(len(arbol.nodos), 7)
        self.assertEqual(len(arbol.ramas), 6)
        self.assertEqual(len(arbol.caminos_terminales()), 4)
        self.assertEqual(len({n.nombre_precio for n in arbol.nodos}), 6)

    def test_h2_nombres_y_orden_circuitos(self):
        arbol = self._arbol()
        self.assertEqual([c.ids for c in arbol.caminos_terminales()], [
            ("S00", "S11", "S21"),
            ("S00", "S11", "S22_C1"),
            ("S00", "S12", "S22_C2"),
            ("S00", "S12", "S23"),
        ])
        self.assertEqual([c.ramas[-1].etiqueta for c in arbol.caminos_terminales()],
                         ["sube", "baja", "sube", "baja"])

    def test_h2_cotizaciones_precisas_con_decimal(self):
        arbol = self._arbol()
        precios = {
            "S00": "1.25000", "S11": "1.25100", "S12": "1.24900",
            "S21": "1.25200", "S22_C1": "1.25000",
            "S22_C2": "1.25000", "S23": "1.24800",
        }
        for id_nodo, bid in precios.items():
            with self.subTest(nodo=id_nodo):
                p = arbol.obtener_nodo(id_nodo).precio
                self.assertIsInstance(p, Price)
                self.assertEqual(p.bid, Decimal(bid))
                self.assertEqual(p.ask - p.bid, SPREAD)

    def test_precio_recombinante_pero_dos_estados_distintos(self):
        arbol = self._arbol()
        estados = arbol.buscar_por_precio("P22")
        self.assertEqual({n.id for n in estados}, {"S22_C1", "S22_C2"})
        self.assertEqual(arbol.padre("S22_C1").id, "S11")
        self.assertEqual(arbol.padre("S22_C2").id, "S12")
        self.assertEqual(estados[0].precio.bid, estados[1].precio.bid)
        self.assertNotEqual(arbol.camino_hasta(estados[0].id).ids,
                            arbol.camino_hasta(estados[1].id).ids)

    def test_horizontes_uno_dos_tres(self):
        for h in (1, 2, 3):
            with self.subTest(h=h):
                arbol = self._arbol(h)
                self.assertEqual(len(arbol.nodos), 2 ** (h + 1) - 1)
                self.assertEqual(len(arbol.caminos_terminales()), 2 ** h)
                self.assertEqual(len({n.nombre_precio for n in arbol.nodos}),
                                 (h + 1) * (h + 2) // 2)
                self.assertTrue(all(c.destino.instante == h
                                    for c in arbol.caminos_terminales()))

    def test_h3_recombinacion_no_fusiona_historias(self):
        arbol = self._arbol(3)
        self.assertEqual(len(arbol.buscar_por_precio("P32")), 3)
        self.assertEqual(len(arbol.buscar_por_precio("P33")), 3)
        self.assertEqual({n.id for n in arbol.buscar_por_precio("P32")},
                         {"S32_C1", "S32_C2", "S32_C4"})

    def test_incremento_personalizado(self):
        arbol = self._arbol(1, "0.00025")
        self.assertEqual(arbol.obtener_nodo("S11").precio.bid, Decimal("1.25025"))
        self.assertEqual(arbol.obtener_nodo("S12").precio.bid, Decimal("1.24975"))

    def test_cada_ejecucion_genera_arbol_independiente(self):
        a, b = self._arbol(), self._arbol()
        self.assertIsNot(a, b)
        self.assertIsNot(a.obtener_nodo("S11"), b.obtener_nodo("S11"))

    def test_probabilidades_no_se_suponen_uniformes(self):
        arbol = self._arbol()
        self.assertTrue(all(r.probabilidad_condicional is None for r in arbol.ramas))
        self.assertTrue(all(c.probabilidad is None for c in arbol.caminos_terminales()))

    def test_entradas_invalidas(self):
        for horizonte in (0, -2, 1.5, True):
            with self.subTest(horizonte=horizonte), self.assertRaises(ValueError):
                DatosMultitrip(self.inicial, horizonte, Decimal("0.00100"))
        for delta in (Decimal("0"), Decimal("-0.00100"), Decimal("NaN")):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                DatosMultitrip(self.inicial, 2, delta)
        with self.assertRaises(TypeError):
            DatosMultitrip(self.inicial, 2, 0.001)
        with self.assertRaises(TypeError):
            self.generador.generar(DatosAciertosFallos(self.inicial, (precio("1.251"),)))
        with self.assertRaises(TypeError):
            DatosMultitrip("1.25000", 2, Decimal("0.00100"))


@dataclass
class ContextoPrueba:
    """Imita el contexto que enviaría un controlador, sin acoplar el módulo."""
    precio_actual: Price
    precios_acierto: tuple = ()
    horizonte: int = 2
    incremento: Decimal = Decimal("0.00100")


class TestServicioGeneracionArbol(unittest.TestCase):
    def test_misma_interfaz_con_dos_generadores(self):
        contexto = ContextoPrueba(precio("1.25000"), (precio("1.25100"),))
        servicio_af = ServicioGeneracionArbol(
            GeneradorAciertosFallos(),
            lambda ctx: DatosAciertosFallos(ctx.precio_actual, ctx.precios_acierto),
        )
        servicio_mt = ServicioGeneracionArbol(
            GeneradorMultitrip(),
            lambda ctx: DatosMultitrip(ctx.precio_actual, ctx.horizonte, ctx.incremento),
        )
        # El controlador solo llama a servicio.generar(contexto) en ambos casos.
        self.assertEqual(len(servicio_af.generar(contexto).caminos_terminales()), 2)
        self.assertEqual(len(servicio_mt.generar(contexto).caminos_terminales()), 4)

    def test_configurador_se_ejecuta_con_contexto_nuevo(self):
        servicio = ServicioGeneracionArbol(
            GeneradorMultitrip(),
            lambda ctx: DatosMultitrip(ctx.precio_actual, ctx.horizonte, ctx.incremento),
        )
        self.assertEqual(servicio.generar(ContextoPrueba(precio("1.25000"), horizonte=1))
                         .obtener_nodo("S11").precio.bid, Decimal("1.25100"))
        self.assertEqual(servicio.generar(ContextoPrueba(precio("1.30000"), horizonte=2))
                         .obtener_nodo("S11").precio.bid, Decimal("1.30100"))


class TestDibujoGeneradores(unittest.TestCase):
    """Comprobación visual: muestra los dos árboles en un escritorio gráfico.

    En Windows/Visual Studio se abren ventanas Matplotlib (hay que cerrarlas
    para que terminen las pruebas). En entornos sin pantalla se verifican las
    figuras sin invocar plt.show(). TREE_MOSTRAR=0 desactiva las ventanas.
    """

    def setUp(self):
        self.dibujador = ArbolDrawing()
        backend = matplotlib.get_backend().lower()
        self.mostrar = (
             os.environ.get("TREE_MOSTRAR", "1") == "1"
             and "agg" not in backend
             and "inline" not in backend
        )

    def _verificar_dibujo(self, arbol, etiquetas_necesarias):
        fig = self.dibujador.draw(arbol, mostrar=self.mostrar)
        try:
            textos = " ".join(texto.get_text() for texto in fig.axes[0].texts)
            for etiqueta in etiquetas_necesarias:
                with self.subTest(etiqueta=etiqueta):
                    self.assertIn(etiqueta, textos)
            self.assertEqual(len(fig.axes), 1)
        finally:
            plt.close(fig)

    def test_dibujar_arbol_aciertos_fallos(self):
        inicial = precio("1.25000")
        aciertos = [precio(f"{Decimal('1.25000') + i * Decimal('0.00100'):.5f}")
                    for i in range(1, 6)]
        arbol = GeneradorAciertosFallos().generar(DatosAciertosFallos(inicial, aciertos))
        self._verificar_dibujo(arbol, ("S00", "S1f", "S3a", "S5a", "Bid", "Ask", "fallo"))

    def test_dibujar_arbol_multitrip(self):
        arbol = GeneradorMultitrip().generar(
            DatosMultitrip(precio("1.25000"), 2, Decimal("0.00100"))
        )
        self._verificar_dibujo(arbol, ("S00", "S11", "S12", "S22_C1", "S22_C2", "P22", "sube", "baja"))

    def test_guardar_dibujo_como_png(self):
        import tempfile
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "subcarpeta" / "arbol.png"
            arbol = GeneradorMultitrip().generar(
                DatosMultitrip(precio("1.25000"), 1, Decimal("0.00100"))
            )
            fig = self.dibujador.draw(arbol, mostrar=False, guardar_en=ruta)
            try:
                self.assertTrue(ruta.exists())
                self.assertGreater(ruta.stat().st_size, 1000)
            finally:
                plt.close(fig)

    def test_dibujador_rechaza_entradas_incorrectas(self):
        with self.assertRaises(TypeError):
            self.dibujador.draw(None, mostrar=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
