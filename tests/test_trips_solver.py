
"""Pruebas de TripsSolver y DibujadorTrips: 3, 4 y 5 instantes.

Ejecutar desde modelo_control:
    python tests/test_trips_solver.py

o bien:
    python -m unittest discover -s tests -p "test_trips_solver.py" -v

Por defecto MUESTRA los graficos, de uno en uno. Cierra cada ventana
para continuar con la siguiente. Para ejecutar sin ventanas:
    Windows PowerShell: $env:SHOW_PLOTS="0"
    Linux/macOS:        SHOW_PLOTS=0 python tests/test_trips_solver.py

NO se guardan imagenes ni se crean carpetas de resultados.
"""

from __future__ import annotations

import math
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path

# Permite ejecutar directamente: python tests/test_trips_solver.py
RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

MOSTRAR_GRAFICOS = os.getenv("SHOW_PLOTS", "1").strip().lower() in {
    "1", "true", "yes", "si", "sí",
}

import matplotlib

if not MOSTRAR_GRAFICOS:
    # Los tests comprueban las figuras sin abrir ventanas.
    matplotlib.use("Agg")

import matplotlib.pyplot as plt

from common.price import Price
from drawing.dibujador_trips import DibujadorTrips
from lp_model.trips_solver import TripsSolver
from lp_model.solver_trips_estrategias import (
    IdentificadorCaminoPorIndice,
    MaximizarConEQdMinimo,
    MaximizarEQTerminal,
    MaximizarEQdEsperadoConProbabilidades,
    MaximizarEQdCaminoC0,
    MaximizarEQdCaminoC3,
    MaximizarEQdP22,
    TripsSolverEstrategia,
)
from market.market import Market
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip


class EstrategiaPrueba(TripsSolverEstrategia):
    """Escenario de prueba con operaciones conocidas y reproducibles.

    - Abre una compra de 0.05 lotes en la raiz.
    - En el primer nodo de subida cierra 0.02 lotes.
    - No vuelve a cerrar esa posicion: se conserva inventario en hojas.
    - Las demas aperturas son decisiones libres del optimizador.

    Fijar esas dos operaciones permite probar el dibujo de aperturas y
    cierres incluso cuando la solucion libre optima seria no operar.
    """

    def __init__(self, raiz_id: str, nodo_subida_id: str):
        self.raiz_id = raiz_id
        self.nodo_subida_id = nodo_subida_id

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        clave_compra = ("new", self.raiz_id, "buy")

        # TripsSolver usa unidades enteras de 0.01 lotes: 5 = 0.05.
        lp.Add(contexto.aperturas[(self.raiz_id, "buy")] == 5)
        lp.Add(contexto.aperturas[(self.raiz_id, "sell")] == 0)

        # Un cierre parcial de 0.02 lotes en la primera subida.
        # La misma posicion permanece abierta en los nodos terminales.
        for (id_nodo, clave_posicion), variable in contexto.cierres.items():
            if clave_posicion != clave_compra:
                continue
            cantidad = 2 if id_nodo == self.nodo_subida_id else 0
            lp.Add(variable == cantidad)

        # El resto del modelo mantiene su objetivo normal.
        MaximizarEQTerminal().aplicar(contexto)


class TestTripsSolver(unittest.TestCase):
    PRECIO_INICIAL = Price(Decimal("1.25000"), Decimal("1.25012"))
    INCREMENTO = Decimal("0.00100")
    PASO_LOTE = Decimal("0.01")

    @staticmethod
    def crear_arbol(instantes: int):
        """instantes=3 -> horizonte=2 -> 7 nodos y 4 caminos."""
        if instantes not in (3, 4, 5):
            raise ValueError("Este test contempla 3, 4 o 5 instantes")

        datos = DatosMultitrip(
            precio_inicial=TestTripsSolver.PRECIO_INICIAL,
            horizonte=instantes - 1,
            incremento=TestTripsSolver.INCREMENTO,
        )
        arbol = GeneradorMultitrip().generar(datos)
        arbol.validar()
        return arbol

    def resolver(self, instantes: int):
        arbol = self.crear_arbol(instantes)
        raiz = arbol.raiz
        hijos = arbol.hijos(raiz.id)
        nodo_subida = next(
            hijo for hijo in hijos
            if hijo.precio.bid > raiz.precio.bid
        )

        # Market real, inicialmente sin posiciones ni BN acumulado.
        market = Market()
        estrategia = EstrategiaPrueba(raiz.id, nodo_subida.id)
        solver = TripsSolver(
            arbol=arbol,
            market=market,
            estrategia=estrategia,
            lots_max=0.10,
            lote_paso=0.01,
        )
        resultado = solver.solve()
        return arbol, resultado, nodo_subida.id

    def resolver_con_estrategia(self, instantes: int, estrategia: TripsSolverEstrategia):
        arbol = self.crear_arbol(instantes)
        market = Market()
        solver = TripsSolver(
            arbol=arbol,
            market=market,
            estrategia=estrategia,
            lots_max=0.10,
            lote_paso=0.01,
        )
        resultado = solver.solve()
        return arbol, resultado

    def comprobar_estructura(self, arbol, resultado, instantes: int):
        numero_nodos = 2 ** instantes - 1
        numero_caminos = 2 ** (instantes - 1)

        self.assertEqual(len(arbol.nodos), numero_nodos)
        self.assertEqual(len(resultado.nodos), numero_nodos)
        self.assertEqual(len(resultado.caminos), numero_caminos)

        raiz_id = arbol.raiz.id
        for camino in resultado.caminos:
            self.assertEqual(len(camino), instantes)
            self.assertEqual(camino[0], raiz_id)
            self.assertEqual(
                resultado.nodos[camino[-1]].instante,
                instantes - 1,
            )
            for anterior, siguiente in zip(camino, camino[1:]):
                self.assertEqual(
                    resultado.nodos[siguiente].padre,
                    anterior,
                )

        # Dos historias distintas pueden alcanzar el mismo precio.
        # No deben convertirse en un unico nodo del solver.
        repetidos = {}
        for nodo in arbol.nodos:
            clave = (
                nodo.instante,
                nodo.precio.bid,
                nodo.precio.ask,
            )
            repetidos.setdefault(clave, []).append(nodo.id)

        self.assertTrue(
            any(len(ids) > 1 for ids in repetidos.values())
        )

    def comprobar_magnitudes(self, resultado):
        nombres = (
            "PLa", "PLd", "delta_BN",
            "BN", "EQa", "EQd",
        )

        for nodo in resultado.nodos.values():
            mag = nodo.magnitudes

            for nombre in nombres:
                self.assertIn(nombre, mag)
                self.assertTrue(
                    math.isfinite(mag[nombre]),
                    (nodo.id, nombre),
                )

            bn_anterior = (
                0.0
                if nodo.padre is None
                else resultado.nodos[
                    nodo.padre
                ].magnitudes["BN"]
            )

            self.assertAlmostEqual(
                mag["BN"],
                bn_anterior + mag["delta_BN"],
                places=5,
            )
            self.assertAlmostEqual(
                mag["EQa"],
                bn_anterior + mag["PLa"],
                places=5,
            )
            self.assertAlmostEqual(
                mag["EQd"],
                mag["BN"] + mag["PLd"],
                places=5,
            )

    def comprobar_operaciones(
        self,
        arbol,
        resultado,
        nodo_subida_id: str,
    ):
        raiz_id = arbol.raiz.id
        raiz = resultado.nodos[raiz_id]
        subida = resultado.nodos[nodo_subida_id]
        id_compra = f"buy@{raiz_id}"

        aperturas = [
            op for op in raiz.operaciones
            if op.tipo == "ABRIR_BUY"
            and op.posicion == id_compra
        ]

        self.assertEqual(len(aperturas), 1)
        self.assertAlmostEqual(
            aperturas[0].lotes, 0.05, places=7
        )
        self.assertEqual(
            aperturas[0].precio,
            arbol.raiz.precio.ask,
        )

        cierres = [
            op for op in subida.operaciones
            if op.tipo == "CERRAR_BUY"
            and op.posicion == id_compra
        ]

        self.assertEqual(len(cierres), 1)
        self.assertAlmostEqual(
            cierres[0].lotes, 0.02, places=7
        )
        self.assertEqual(
            cierres[0].precio,
            arbol.obtener_nodo(
                nodo_subida_id
            ).precio.bid,
        )

        # P&L realizado en la primera subida.
        esperado_delta_bn = float(
            Decimal("0.02")
            * (
                arbol.obtener_nodo(
                    nodo_subida_id
                ).precio.bid
                - arbol.raiz.precio.ask
            )
            / Decimal("0.00001")
        )

        self.assertAlmostEqual(
            subida.magnitudes["delta_BN"],
            esperado_delta_bn,
            places=5,
        )

        # En cada hoja quedan 0.03 o 0.05 lotes.
        # NO existe liquidacion terminal obligatoria.
        for camino in resultado.caminos:
            lotes_abiertos = Decimal("0")

            for nid in camino:
                for op in resultado.nodos[nid].operaciones:
                    if op.posicion != id_compra:
                        continue

                    if op.tipo == "ABRIR_BUY":
                        lotes_abiertos += Decimal(
                            str(op.lotes)
                        )
                    elif op.tipo == "CERRAR_BUY":
                        lotes_abiertos -= Decimal(
                            str(op.lotes)
                        )

                    self.assertGreaterEqual(
                        lotes_abiertos,
                        Decimal("-0.0000001"),
                    )

            self.assertGreater(
                lotes_abiertos,
                Decimal("0"),
            )

    def comprobar_no_anticipatividad(self, resultado):
        """Un nodo compartido por caminos tiene una sola decision."""
        operaciones_por_nodo = {}

        for camino in resultado.caminos:
            for nid in camino:
                firmas = tuple(
                    (
                        op.tipo,
                        op.posicion,
                        round(float(op.lotes), 8),
                        str(op.precio),
                    )
                    for op in resultado.nodos[nid].operaciones
                )

                if nid in operaciones_por_nodo:
                    self.assertEqual(
                        operaciones_por_nodo[nid],
                        firmas,
                    )
                else:
                    operaciones_por_nodo[nid] = firmas

    def comprobar_y_mostrar_graficos(
        self,
        resultado,
        instantes: int,
    ):
        dibujador = DibujadorTrips(
            font_precio=16,
            font_magnitud=16,
            font_posicion=16,
            font_cierre=15,
        )

        # PRIMERO: arbol completo.
        print(
            f"\n[{instantes} instantes] Arbol completo"
        )

        fig = dibujador.dibujar_arbol(
            resultado,
            mostrar=False,
        )

        self.assertEqual(len(fig.axes), 2)

        if MOSTRAR_GRAFICOS:
            plt.show(block=True)

        plt.close(fig)

        # DESPUES: todos los caminos individuales.
        for indice in range(len(resultado.caminos)):
            print(
                f"[{instantes} instantes] "
                f"Camino {indice + 1}/"
                f"{len(resultado.caminos)}"
            )

            fig = dibujador.dibujar_camino(
                resultado,
                indice=indice,
                mostrar=False,
            )

            self.assertEqual(len(fig.axes), 2)

            if MOSTRAR_GRAFICOS:
                plt.show(block=True)

            plt.close(fig)

        # ==========================================
        # GUARDADO EN DISCO DESACTIVADO
        # ==========================================
        #
        # Si alguna vez se quiere guardar una figura:
        #
        # fig.savefig(
        #     "trips.png",
        #     dpi=200,
        #     bbox_inches="tight",
        # )
        #
        # Aqui NO se llama a savefig.
        # Tampoco se crean carpetas de resultados.

    def comprobar_instantes(self, instantes: int):
        arbol, resultado, nodo_subida_id = self.resolver(
            instantes
        )

        self.comprobar_estructura(
            arbol,
            resultado,
            instantes,
        )

        self.comprobar_magnitudes(resultado)

        self.comprobar_operaciones(
            arbol,
            resultado,
            nodo_subida_id,
        )

        self.comprobar_no_anticipatividad(resultado)

        print(
            f"\nRESULTADO: {instantes} instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(
            resultado,
            instantes,
        )

    def kktest_3_instantes(self):
        self.comprobar_instantes(3)

    def kkkest_4_instantes(self):
        self.comprobar_instantes(4)

    def kktest_5_instantes(self):
        self.comprobar_instantes(5)

    def test_3_instantes_libre_max_total_equity(self):
        """
        Maximiza EQd del camino C0, que termina en S21.
        """

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=MaximizarEQTerminal(),
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        print(
            f"\nRESULTADO PROB UNIFORMES: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        print(
            f"\nRESULTADO C0: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        


    def kktest_3_instantes_camino_C0(self):
        """
        Maximiza EQd del camino C0, que termina en S21.
        """

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=MaximizarEQdCaminoC0(),
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        print(
            f"\nRESULTADO PROB UNIFORMES: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        print(
            f"\nRESULTADO C0: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        self.assertIn("S21", resultado.nodos)
        eqd_s21 = resultado.nodos["S21"].magnitudes["EQd"]
        self.assertAlmostEqual(resultado.objetivo, eqd_s21, places=6)

    def kktest_3_instantes_caminos_S22(self):
        """
        Maximiza EQd agregado de los nodos S22_C1 y S22_C2.
        """

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=MaximizarEQdP22(),
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        print(
            f"\nRESULTADO PROB SESGADAS: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        print(
            f"\nRESULTADO S22: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        self.assertIn("S22_C1", resultado.nodos)
        self.assertIn("S22_C2", resultado.nodos)
        eqd_s22 = (
            resultado.nodos["S22_C1"].magnitudes["EQd"]
            + resultado.nodos["S22_C2"].magnitudes["EQd"]
        )
        self.assertAlmostEqual(resultado.objetivo, eqd_s22, places=6)

    def kktest_3_instantes_camino_C3(self):
        """
        Maximiza EQd del camino C3, que termina en S23.
        """

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=MaximizarEQdCaminoC3(),
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        print(
            f"\nRESULTADO C3: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        self.assertIn("S23", resultado.nodos)
        eqd_s23 = resultado.nodos["S23"].magnitudes["EQd"]
        self.assertAlmostEqual(resultado.objetivo, eqd_s23, places=6)

    def kktest_3_instantes_probabilidades_uniformes(self):
        """Objetivo: validar EQd esperado con probabilidad 0.25 en cada camino.

        Se comprueba que:
        1) La estrategia por probabilidades usa la identificación C0..C3.
        2) El objetivo coincide con la suma ponderada de EQd terminal.
        3) Se respeta la cota de pérdidas EQd >= -2.0 en todas las hojas.
        """

        probabilidades = {
            "C0": 0.25,
            "C1": 0.25,
            "C2": 0.25,
            "C3": 0.25,
        }
        estrategia = MaximizarEQdEsperadoConProbabilidades(
            probabilidades_por_camino=probabilidades,
            identificador_camino=IdentificadorCaminoPorIndice("C"),
            umbral_perdidas=2.0,
        )

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=estrategia,
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        esperado = 0.0
        for indice_camino, camino in enumerate(resultado.caminos):
            id_camino = f"C{indice_camino}"
            hoja = camino[-1]
            esperado += (
                probabilidades[id_camino]
                * resultado.nodos[hoja].magnitudes["EQd"]
            )

        self.assertAlmostEqual(resultado.objetivo, esperado, places=6)

    def test_3_instantes_maximizar_c0_c1_con_restriccion_c3(self):
        """Objetivo: validar suma de EQd en C0/C1 con piso específico en C3.

        Caso de uso cubierto:
        - Función objetivo: maximizar EQd(C0) + EQd(C1)
        - Restricción: EQd(C3) >= -10.0

        Además, la prueba verifica que la estrategia configurable admite la
        selección explícita de caminos objetivo y umbrales mínimos por camino.
        """

        estrategia = MaximizarConEQdMinimo(
            caminos_objetivo=["C0", "C1"],
            eqd_minimos_por_camino={
                "C2": -2.0,
                "C3": -2.0,
            },
            identificador_camino=IdentificadorCaminoPorIndice("C"),
        )

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=estrategia,
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        print(
            f"\nRESULTADO C0+C1 con piso C2/C3: 3 instantes, "
            f"{len(resultado.nodos)} nodos, "
            f"{len(resultado.caminos)} caminos, "
            f"objetivo={resultado.objetivo:.4f}"
        )

        self.comprobar_y_mostrar_graficos(resultado, 3)

        hoja_c0 = resultado.caminos[0][-1]
        hoja_c1 = resultado.caminos[1][-1]
        hoja_c2 = resultado.caminos[2][-1]
        hoja_c3 = resultado.caminos[3][-1]

        eqd_c0 = resultado.nodos[hoja_c0].magnitudes["EQd"]
        eqd_c1 = resultado.nodos[hoja_c1].magnitudes["EQd"]
        eqd_c2 = resultado.nodos[hoja_c3].magnitudes["EQd"]
        eqd_c3 = resultado.nodos[hoja_c3].magnitudes["EQd"]

        self.assertAlmostEqual(resultado.objetivo, eqd_c0 + eqd_c1, places=6)
        self.assertGreaterEqual(eqd_c2, -2.0 - 1e-6)
        self.assertGreaterEqual(eqd_c3, -2.0 - 1e-6)

    def test_3_instantes_probabilidades_sesgadas(self):
        """Objetivo: validar ponderación no uniforme de caminos.

        Escenario solicitado:
        - C0 con probabilidad 0.5
        - C3 con probabilidad 0.1
        - C1 y C2 con el resto (0.2 y 0.2)

        El test verifica que el valor objetivo del solver coincide con la suma
        ponderada de EQd en hojas usando dichas probabilidades.
        """

        probabilidades = {
            "C0": 0.5,
            "C1": 0.2,
            "C2": 0.2,
            "C3": 0.1,
        }
        estrategia = MaximizarEQdEsperadoConProbabilidades(
            probabilidades_por_camino=probabilidades,
            identificador_camino=IdentificadorCaminoPorIndice("C"),
            umbral_perdidas=2.0,
        )

        arbol, resultado = self.resolver_con_estrategia(
            instantes=3,
            estrategia=estrategia,
        )

        self.comprobar_estructura(arbol, resultado, 3)
        self.comprobar_magnitudes(resultado)

        esperado = 0.0
        for indice_camino, camino in enumerate(resultado.caminos):
            id_camino = f"C{indice_camino}"
            hoja = camino[-1]
            esperado += (
                probabilidades[id_camino]
                * resultado.nodos[hoja].magnitudes["EQd"]
            )

        self.assertAlmostEqual(resultado.objetivo, esperado, places=6)


        
if __name__ == "__main__":
    unittest.main(verbosity=2)
