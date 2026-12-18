# -*- coding: cp1252 -*-
"""Experimentos de beneficio/riesgo para TripsSolver.

Objetivo del script:
- Ejecutar experimentos aislados, uno por función, fuera de unittest.
- Mantener un formato reproducible para comparar estrategias.
- Mostrar gráficos del árbol completo y de cada camino.

Ejecución desde `modelo_control`:
    python experiments/experiments_trips_solver.py

Opcional (sin ventanas de gráficos):
    Windows PowerShell: $env:SHOW_PLOTS="0"

Notas:
- Este módulo se inicia con 3 experimentos de la matriz.
- La estructura está preparada para añadir los siguientes experimentos.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

# Permite ejecutar directamente: python experiments/experiments_trips_solver.py
RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

MOSTRAR_GRAFICOS = os.getenv("SHOW_PLOTS", "1").strip().lower() in {
    "1", "true", "yes", "si", "sí",
}

if not MOSTRAR_GRAFICOS:
    os.environ.setdefault("MPLBACKEND", "Agg")

from common.price import Price
from lp_model.solver_trips_estrategias import (
    CustomEstrategia,
    IdentificadorCaminoPorIndice,
    MaximizarBeneficioRiesgoPonderado,
    MaximizarConEQdMinimo,
    MaximizarEQTerminal,
    MaximizarEQdEsperadoConProbabilidades,
)
from lp_model.trips_solver import TripsSolver
from market.market import Market
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip


@dataclass
class ConfigExperimentos:
    instantes: int = 3
    precio_inicial: Price = Price(Decimal("1.25000"), Decimal("1.25012"))
    incremento: Decimal = Decimal("0.00100")
    lots_max: float = 0.10
    lote_paso: float = 0.01


class ExperimentosTripsSolver:
    """Conjunto de experimentos parametrizables para TripsSolver.

    Se define una función por experimento para que cada caso sea extensible
    de forma independiente: parámetros propios, validaciones específicas,
    trazas adicionales y posteriores comparativas entre estrategias.
    """

    def __init__(self, config: ConfigExperimentos):
        self.config = config

    def crear_arbol(self):
        if self.config.instantes < 3:
            raise ValueError("instantes debe ser >= 3")

        datos = DatosMultitrip(
            precio_inicial=self.config.precio_inicial,
            horizonte=self.config.instantes - 1,
            incremento=self.config.incremento,
        )
        arbol = GeneradorMultitrip().generar(datos)
        arbol.validar()
        return arbol

    def resolver_con_estrategia(self, estrategia):
        arbol = self.crear_arbol()
        solver = TripsSolver(
            arbol=arbol,
            market=Market(),
            estrategia=estrategia,
            lots_max=self.config.lots_max,
            lote_paso=self.config.lote_paso,
        )
        resultado = solver.solve()
        return arbol, resultado

    @staticmethod
    def _resumen_hojas(resultado):
        resumen = []
        for indice_camino, camino in enumerate(resultado.caminos):
            hoja = camino[-1]
            eqd = resultado.nodos[hoja].magnitudes["EQd"]
            resumen.append((indice_camino, hoja, eqd))
        return resumen

    @staticmethod
    def _probabilidades_equiprobables(resultado):
        total = len(resultado.caminos)
        if total == 0:
            return {}
        prob = 1.0 / total
        return {f"C{i}": prob for i in range(total)}

    @staticmethod
    def _probabilidades_equiprobables_por_cantidad(total_caminos: int):
        if total_caminos <= 0:
            return {}
        prob = 1.0 / total_caminos
        return {f"C{i}": prob for i in range(total_caminos)}

    def _calcular_kpis(self, resultado, probabilidades_por_camino):
        esperado_eqd = 0.0
        prob_perdida = 0.0
        peor_eqd = None

        for indice_camino, _, eqd in self._resumen_hojas(resultado):
            id_camino = f"C{indice_camino}"
            prob = float(probabilidades_por_camino[id_camino])

            esperado_eqd += prob * eqd
            if eqd < 0.0:
                prob_perdida += prob

            if peor_eqd is None or eqd < peor_eqd:
                peor_eqd = eqd

        return {
            "E_EQd": esperado_eqd,
            "min_EQd": (peor_eqd if peor_eqd is not None else 0.0),
            "P_perdida": prob_perdida,
        }

    @staticmethod
    def _tiene_operaciones(resultado) -> bool:
        return any(len(nodo.operaciones) > 0 for nodo in resultado.nodos.values())

    def _calcular_cvar(self, resultado, probabilidades_por_camino, cola_prob: float = 0.25):
        """Calcula CVaR sobre EQd terminal conservando el signo original.

        Convención usada:
        - `cola_prob` representa la masa de probabilidad de la cola izquierda
          (peores escenarios por EQd).
        - El valor resultante es la media ponderada de EQd en esa cola.
        - Si la cola contiene pérdidas, CVaR saldrá negativo.
        """
        if not (0.0 < cola_prob <= 1.0):
            raise ValueError("cola_prob debe estar en (0, 1].")

        escenarios = []
        for indice_camino, _, eqd in self._resumen_hojas(resultado):
            id_camino = f"C{indice_camino}"
            prob = float(probabilidades_por_camino[id_camino])
            escenarios.append((eqd, prob))

        escenarios.sort(key=lambda x: x[0])  # peor EQd primero

        restante = cola_prob
        acumulado = 0.0
        for eqd, prob in escenarios:
            if restante <= 1e-12:
                break
            fraccion = min(prob, restante)
            acumulado += eqd * fraccion
            restante -= fraccion

        return acumulado / cola_prob

    def _calcular_downside_esperado(self, resultado, probabilidades_por_camino):
        """Devuelve downside esperado con signo y en valor absoluto."""
        downside_signado = 0.0
        downside_abs = 0.0
        for indice_camino, _, eqd in self._resumen_hojas(resultado):
            id_camino = f"C{indice_camino}"
            prob = float(probabilidades_por_camino[id_camino])
            perdida_signada = min(0.0, eqd)
            downside_signado += prob * perdida_signada
            downside_abs += prob * (-perdida_signada)
        return {
            "downside_signado": downside_signado,
            "downside_abs": downside_abs,
        }

    @staticmethod
    def _frontera_no_dominada(puntos: list[dict]):
        """Devuelve los puntos no dominados maximizando beneficio y min(EQd).

        Criterio de dominancia usado:
        - Un punto A está dominado por B si:
          B.E[EQd] >= A.E[EQd] y B.min(EQd) >= A.min(EQd),
          con mejora estricta en al menos una de las dos magnitudes.
        """
        no_dominados = []
        for i, p in enumerate(puntos):
            dominado = False
            for j, q in enumerate(puntos):
                if i == j:
                    continue
                mejor_o_igual_beneficio = q["E_EQd"] >= p["E_EQd"]
                mejor_o_igual_riesgo = q["min_EQd"] >= p["min_EQd"]
                estrictamente_mejor = (
                    q["E_EQd"] > p["E_EQd"]
                    or q["min_EQd"] > p["min_EQd"]
                )
                if mejor_o_igual_beneficio and mejor_o_igual_riesgo and estrictamente_mejor:
                    dominado = True
                    break
            if not dominado:
                no_dominados.append(p)

        no_dominados.sort(key=lambda x: (x["min_EQd"], x["E_EQd"]))
        return no_dominados

    def _imprimir_resumen(self, nombre: str, resultado, probabilidades_por_camino):
        print("\n" + "=" * 78)
        print(f"EXPERIMENTO: {nombre}")
        print("=" * 78)
        print(
            f"instantes={self.config.instantes}, "
            f"nodos={len(resultado.nodos)}, "
            f"caminos={len(resultado.caminos)}, "
            f"objetivo={resultado.objetivo:.6f}"
        )

        print("\nEQd terminal por camino:")
        for indice_camino, hoja, eqd in self._resumen_hojas(resultado):
            print(f"  C{indice_camino}: hoja={hoja}, EQd={eqd:.6f}")

        kpis = self._calcular_kpis(resultado, probabilidades_por_camino)
        print("\nKPIs beneficio/riesgo:")
        print(f"  E[EQd]      = {kpis['E_EQd']:.6f}")
        print(f"  min(EQd)    = {kpis['min_EQd']:.6f}")
        print(f"  P(perdida)  = {kpis['P_perdida']:.6f}")

    def _mostrar_graficos(
        self,
        resultado,
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        try:
            import matplotlib.pyplot as plt
            from drawing.dibujador_trips import DibujadorTrips
        except ModuleNotFoundError as ex:
            print(
                "\nNo se pudieron mostrar graficos porque falta una dependencia: "
                f"{ex}."
            )
            return

        dibujador = DibujadorTrips(
            font_precio=13,
            font_magnitud=13,
            font_posicion=6,
            font_cierre=6,
        )

        if mostrar_grafico_arbol:
            print("\nGráfico 1: árbol completo")
            fig = dibujador.dibujar_arbol(resultado, mostrar=False)
            if MOSTRAR_GRAFICOS:
                plt.show(block=True)
            plt.close(fig)

        if mostrar_graficos_caminos:
            for indice in range(len(resultado.caminos)):
                print(f"Gráfico camino {indice + 1}/{len(resultado.caminos)}")
                fig = dibujador.dibujar_camino(
                    resultado,
                    indice=indice,
                    mostrar=False,
                )
                if MOSTRAR_GRAFICOS:
                    plt.show(block=True)
                plt.close(fig)

    def experimento_01_sistema_libre_maximizar_suma_equities(
        self,
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        """Experimento M01: sistema libre maximizando suma de EQd terminal.

        Alcance del experimento:
        - Se usa un objetivo de beneficio puro: maximizar la suma de `EQd`
          en todas las hojas terminales, sin restricciones explícitas de riesgo.
        - Este caso es la referencia base de rendimiento del modelo cuando no
          imponemos protección de pérdidas ni sesgos de probabilidad.
        - Permite responder: "¿qué hace TripsSolver cuando solo le pido ganar
          lo máximo posible en agregado terminal?".
        - El resultado de este experimento se utilizará como baseline para
          comparar en etapas posteriores cuánto beneficio se sacrifica al
          introducir controles de riesgo.

        Salidas esperadas:
        - Objetivo terminal alto en términos absolutos.
        - Posible dispersión entre caminos ganadores y perdedores, al no haber
          límites de downside.
        """
        _, resultado = self.resolver_con_estrategia(MaximizarEQTerminal())
        probabilidades = self._probabilidades_equiprobables(resultado)
        self._imprimir_resumen(
            "M01 - Sistema libre: maximizar suma de EQd",
            resultado,
            probabilidades,
        )
        self._mostrar_graficos(
            resultado,
            mostrar_grafico_arbol=mostrar_grafico_arbol,
            mostrar_graficos_caminos=mostrar_graficos_caminos,
        )
        return resultado

    def experimento_05_barrido_parametrico(
        self,
        epsilon_rejilla: tuple[float, ...] | None = None,
        probabilidades_por_camino: dict[str, float] | None = None,
        cola_prob_cvar: float = 0.25,
        mostrar_grafico_arbol: bool = False,
        mostrar_graficos_caminos: bool = False,
    ):
        """Experimento M05: barrido paramétrico para curva beneficio/riesgo.

        Objetivo del experimento:
        - Construir una curva beneficio/riesgo variando sistemáticamente
          el parámetro de seguridad `epsilon`.
        - Identificar puntos eficientes (no dominados) para discusión de
          trade-off con negocio/inversión.

        Formulación aplicada por cada valor de `epsilon`:
        - Estrategia de optimización: maximizar EQd esperado con
          probabilidades por camino.
        - Restricción de riesgo global por hoja: `EQd >= -epsilon`.

        Métricas reportadas por punto de rejilla:
        - `E[EQd]` (beneficio esperado)
        - `min(EQd)` (peor caso, con signo)
        - `P(perdida)`
        - `CVaR` de cola izquierda

        Criterio "No dominancia":
        - Se calcula la frontera eficiente en el plano
          (`E[EQd]`, `min(EQd)`) maximizando ambas magnitudes.
        """
        if not epsilon_rejilla:
            epsilon_rejilla = (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0)

        if probabilidades_por_camino is None:
            probabilidades_por_camino = {
                "C0": 0.30,
                "C1": 0.25,
                "C2": 0.25,
                "C3": 0.20,
            }

        total_caminos = len(list(self.crear_arbol().hojas()))
        probabilidades = {
            f"C{i}": float(probabilidades_por_camino.get(f"C{i}", 0.0))
            for i in range(total_caminos)
        }
        suma_probs = sum(probabilidades.values())
        if suma_probs <= 0.0:
            raise ValueError("Las probabilidades de M05 no pueden sumar cero.")
        probabilidades = {k: (v / suma_probs) for k, v in probabilidades.items()}

        puntos = []
        mejor_resultado = None
        mejor_esperado = None

        print("\n" + "=" * 78)
        print("EXPERIMENTO: M05 - Barrido parametrico epsilon")
        print("=" * 78)
        print(f"rejilla epsilon={tuple(float(e) for e in epsilon_rejilla)}")

        for epsilon in epsilon_rejilla:
            estrategia = MaximizarEQdEsperadoConProbabilidades(
                probabilidades_por_camino=probabilidades,
                identificador_camino=IdentificadorCaminoPorIndice("C"),
                umbral_perdidas=float(epsilon),
            )
            _, resultado = self.resolver_con_estrategia(estrategia)
            kpis = self._calcular_kpis(resultado, probabilidades)
            cvar = self._calcular_cvar(
                resultado,
                probabilidades_por_camino=probabilidades,
                cola_prob=cola_prob_cvar,
            )

            punto = {
                "epsilon": float(epsilon),
                "resultado": resultado,
                "E_EQd": kpis["E_EQd"],
                "min_EQd": kpis["min_EQd"],
                "P_perdida": kpis["P_perdida"],
                "CVaR": cvar,
            }
            puntos.append(punto)

            print(
                f"  eps={punto['epsilon']:.4f} | "
                f"E[EQd]={punto['E_EQd']:.6f} | "
                f"min(EQd)={punto['min_EQd']:.6f} | "
                f"P(perdida)={punto['P_perdida']:.6f} | "
                f"CVaR={punto['CVaR']:.6f}"
            )

            if mejor_esperado is None or punto["E_EQd"] > mejor_esperado:
                mejor_esperado = punto["E_EQd"]
                mejor_resultado = resultado

        frontera = self._frontera_no_dominada(puntos)

        print("\nFrontera eficiente (no dominada):")
        for p in frontera:
            print(
                f"  eps={p['epsilon']:.4f} | "
                f"E[EQd]={p['E_EQd']:.6f} | min(EQd)={p['min_EQd']:.6f}"
            )

        if mejor_resultado is not None:
            print("\nDetalle del punto con mayor E[EQd] del barrido:")
            self._imprimir_resumen(
                "M05 - Punto seleccionado (max E[EQd])",
                mejor_resultado,
                probabilidades,
            )

            self._mostrar_graficos(
                mejor_resultado,
                mostrar_grafico_arbol=mostrar_grafico_arbol,
                mostrar_graficos_caminos=mostrar_graficos_caminos,
            )

        return {
            "puntos": puntos,
            "frontera_no_dominada": frontera,
            "probabilidades": probabilidades,
        }

    def experimento_06_metodo_ponderado(
        self,
        lambda_rejilla: tuple[float, ...] = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
        probabilidades_por_camino: dict[str, float] | None = None,
        cola_prob_cvar: float = 0.25,
        mostrar_grafico_arbol: bool = False,
        mostrar_graficos_caminos: bool = False,
    ):
        """Experimento M06: método ponderado beneficio/riesgo por lambda.

        Objetivo del experimento:
        - Ajustar el apetito de riesgo mediante `lambda` en [0,1].
        - Construir una aproximación de frente de Pareto beneficio-riesgo.

        Modelo por cada lambda:
        - Beneficio: `E[EQd]`.
        - Riesgo: `downside_abs` esperado (pérdida esperada en valor absoluto).
        - Objetivo: maximizar
          `lambda * E[EQd] - (1-lambda) * downside_abs`.

        Interpretación de lambda:
        - lambda=1.0: prioridad total a beneficio esperado.
        - lambda=0.0: prioridad total a reducción de pérdida esperada.

        Salida del experimento:
        - Tabla de resultados por lambda.
        - Puntos no dominados en el plano (beneficio alto, riesgo bajo).
        - Verificación de monotonicidad razonable de tendencia.
        - Informe detallado por pantalla con mejores soluciones por criterio.
        """
        if probabilidades_por_camino is None:
            probabilidades_por_camino = {
                "C0": 0.40,
                "C1": 0.30,
                "C2": 0.20,
                "C3": 0.10,
            }

        total_caminos = len(list(self.crear_arbol().hojas()))
        probabilidades = {
            f"C{i}": float(probabilidades_por_camino.get(f"C{i}", 0.0))
            for i in range(total_caminos)
        }
        suma_probs = sum(probabilidades.values())
        if suma_probs <= 0.0:
            raise ValueError("Las probabilidades de M06 no pueden sumar cero.")
        probabilidades = {k: (v / suma_probs) for k, v in probabilidades.items()}

        lambdas = [float(l) for l in lambda_rejilla]
        for l in lambdas:
            if not (0.0 <= l <= 1.0):
                raise ValueError(f"lambda fuera de rango [0,1]: {l}")

        puntos = []
        mejor_esperado_punto = None

        print("\n" + "=" * 78)
        print("EXPERIMENTO: M06 - Metodo ponderado lambda")
        print("=" * 78)
        print(f"rejilla lambda={tuple(lambdas)}")

        for lmb in lambdas:
            estrategia = MaximizarBeneficioRiesgoPonderado(
                probabilidades_por_camino=probabilidades,
                lambda_beneficio=lmb,
                identificador_camino=IdentificadorCaminoPorIndice("C"),
            )
            _, resultado = self.resolver_con_estrategia(estrategia)
            kpis = self._calcular_kpis(resultado, probabilidades)
            downside = self._calcular_downside_esperado(resultado, probabilidades)
            cvar = self._calcular_cvar(
                resultado,
                probabilidades_por_camino=probabilidades,
                cola_prob=cola_prob_cvar,
            )

            punto = {
                "lambda": lmb,
                "resultado": resultado,
                "objetivo": resultado.objetivo,
                "E_EQd": kpis["E_EQd"],
                "min_EQd": kpis["min_EQd"],
                "P_perdida": kpis["P_perdida"],
                "downside_signado": downside["downside_signado"],
                "downside_abs": downside["downside_abs"],
                "CVaR": cvar,
            }
            puntos.append(punto)

            print(
                f"  lambda={lmb:.2f} | "
                f"E[EQd]={punto['E_EQd']:.6f} | "
                f"downside_abs={punto['downside_abs']:.6f} | "
                f"min(EQd)={punto['min_EQd']:.6f} | "
                f"P(perdida)={punto['P_perdida']:.6f}"
            )

            if mejor_esperado_punto is None or punto["E_EQd"] > mejor_esperado_punto["E_EQd"]:
                mejor_esperado_punto = punto

        # No dominancia beneficio-riesgo:
        # domina quien tiene mayor E[EQd] y menor downside_abs.
        no_dominados = []
        for i, p in enumerate(puntos):
            dominado = False
            for j, q in enumerate(puntos):
                if i == j:
                    continue
                mejor_o_igual_beneficio = q["E_EQd"] >= p["E_EQd"]
                mejor_o_igual_riesgo = q["downside_abs"] <= p["downside_abs"]
                estrictamente_mejor = (
                    q["E_EQd"] > p["E_EQd"]
                    or q["downside_abs"] < p["downside_abs"]
                )
                if mejor_o_igual_beneficio and mejor_o_igual_riesgo and estrictamente_mejor:
                    dominado = True
                    break
            if not dominado:
                no_dominados.append(p)

        no_dominados.sort(key=lambda x: (x["downside_abs"], -x["E_EQd"]))

        print("\nPareto beneficio-riesgo (no dominados):")
        for p in no_dominados:
            print(
                f"  lambda={p['lambda']:.2f} | E[EQd]={p['E_EQd']:.6f} | "
                f"downside_abs={p['downside_abs']:.6f}"
            )

        # Monotonia razonable (diagnóstico, no hard-fail).
        puntos_ordenados = sorted(puntos, key=lambda x: x["lambda"])
        violaciones_beneficio = 0
        violaciones_riesgo = 0
        for previo, actual in zip(puntos_ordenados, puntos_ordenados[1:]):
            if actual["E_EQd"] + 1e-8 < previo["E_EQd"]:
                violaciones_beneficio += 1
            if actual["downside_abs"] + 1e-8 < previo["downside_abs"]:
                violaciones_riesgo += 1

        print("\nChequeo de monotonia razonable al subir lambda:")
        print(f"  Violaciones en beneficio esperado (debería subir): {violaciones_beneficio}")
        print(f"  Violaciones en downside_abs (suele subir): {violaciones_riesgo}")

        mejor_riesgo_punto = min(puntos, key=lambda x: x["downside_abs"])
        mejor_pareto_compromiso = max(
            no_dominados,
            key=lambda x: (x["E_EQd"] - x["downside_abs"]),
        )

        print("\nINFORME DETALLADO M06 (copiar/pegar):")
        print("-" * 78)
        print("Criterio A: Máximo beneficio esperado E[EQd]")
        print(
            f"  lambda={mejor_esperado_punto['lambda']:.2f}, "
            f"E[EQd]={mejor_esperado_punto['E_EQd']:.6f}, "
            f"downside_abs={mejor_esperado_punto['downside_abs']:.6f}, "
            f"min(EQd)={mejor_esperado_punto['min_EQd']:.6f}, "
            f"CVaR={mejor_esperado_punto['CVaR']:.6f}"
        )
        print("Criterio B: Mínimo riesgo downside_abs")
        print(
            f"  lambda={mejor_riesgo_punto['lambda']:.2f}, "
            f"E[EQd]={mejor_riesgo_punto['E_EQd']:.6f}, "
            f"downside_abs={mejor_riesgo_punto['downside_abs']:.6f}, "
            f"min(EQd)={mejor_riesgo_punto['min_EQd']:.6f}, "
            f"CVaR={mejor_riesgo_punto['CVaR']:.6f}"
        )
        print("Criterio C: Mejor compromiso en frente de Pareto")
        print(
            f"  lambda={mejor_pareto_compromiso['lambda']:.2f}, "
            f"E[EQd]={mejor_pareto_compromiso['E_EQd']:.6f}, "
            f"downside_abs={mejor_pareto_compromiso['downside_abs']:.6f}, "
            f"min(EQd)={mejor_pareto_compromiso['min_EQd']:.6f}, "
            f"CVaR={mejor_pareto_compromiso['CVaR']:.6f}"
        )

        if mejor_esperado_punto is not None:
            print("\nDetalle de la solución elegida para visualizar (mayor E[EQd]):")
            self._imprimir_resumen(
                "M06 - Punto seleccionado (max E[EQd])",
                mejor_esperado_punto["resultado"],
                probabilidades,
            )
            self._mostrar_graficos(
                mejor_esperado_punto["resultado"],
                mostrar_grafico_arbol=mostrar_grafico_arbol,
                mostrar_graficos_caminos=mostrar_graficos_caminos,
            )

        return {
            "puntos": puntos,
            "pareto_no_dominado": no_dominados,
            "probabilidades": probabilidades,
            "violaciones_monotonia_beneficio": violaciones_beneficio,
            "violaciones_monotonia_riesgo": violaciones_riesgo,
            "mejor_por_beneficio": mejor_esperado_punto,
            "mejor_por_riesgo": mejor_riesgo_punto,
            "mejor_por_compromiso": mejor_pareto_compromiso,
        }

    def experimento_04_pisos_por_caminos_adversos(
        self,
        caminos_objetivo: tuple[str, ...] = ("C0", "C1"),
        minimos_por_camino: dict[str, float] | None = None,
        probabilidades_por_camino: dict[str, float] | None = None,
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        """Experimento M04: pisos por caminos adversos.

        Objetivo del experimento:
        - Blindar escenarios concretos considerados adversos imponiendo pisos
          mínimos de `EQd` por camino terminal.
        - Mantener crecimiento en caminos de interés mediante un objetivo
          selectivo de beneficio.

        Formulación aplicada en este experimento:
        - Objetivo: maximizar la suma ponderada por probabilidad de `EQd` en
          `caminos_objetivo`.
        - Restricciones: para cada camino declarado en `minimos_por_camino`,
          imponer `EQd[camino] >= minimo`.

        Uso típico:
        - Priorizar C0 y C1 (escenarios favorables/intermedios).
        - Proteger C2 y C3 (escenarios adversos) con pisos negativos acotados.

        Criterio de aceptación:
        - Todas las restricciones de piso deben cumplirse en la solución final.
        """
        if minimos_por_camino is None:
            minimos_por_camino = {
                "C1": 0.0,
                "C2": -2.0,
                "C3": -2.0,
            }

        if probabilidades_por_camino is None:
            probabilidades_por_camino = {
                "C0": 0.50,
                "C1": 0.30,
                "C2": 0.15,
                "C3": 0.05,
            }

        total_caminos = len(list(self.crear_arbol().hojas()))
        probabilidades_completas = {
            f"C{i}": float(probabilidades_por_camino.get(f"C{i}", 0.0))
            for i in range(total_caminos)
        }
        suma_probs = sum(probabilidades_completas.values())
        if suma_probs <= 0.0:
            raise ValueError("Las probabilidades de M04 no pueden sumar cero.")
        probabilidades_objetivo = {
            k: (v / suma_probs) for k, v in probabilidades_completas.items()
        }

        estrategia = MaximizarConEQdMinimo(
            caminos_objetivo=list(caminos_objetivo),
            eqd_minimos_por_camino=minimos_por_camino,
            probabilidades_por_camino=probabilidades_objetivo,
            identificador_camino=IdentificadorCaminoPorIndice("C"),
        )

        _, resultado = self.resolver_con_estrategia(estrategia)

        probabilidades_por_camino = {
            f"C{i}": float(probabilidades_objetivo.get(f"C{i}", 0.0))
            for i in range(len(resultado.caminos))
        }

        self._imprimir_resumen(
            "M04 - Pisos por caminos adversos",
            resultado,
            probabilidades_por_camino,
        )

        print("\nVerificación de pisos por camino:")
        resumen = {f"C{i}": eqd for i, _, eqd in self._resumen_hojas(resultado)}
        for camino, minimo in minimos_por_camino.items():
            eqd = resumen.get(camino)
            if eqd is None:
                print(f"  {camino}: no existe en este horizonte")
                continue
            estado = "OK" if eqd >= minimo - 1e-6 else "NO CUMPLE"
            print(f"  {camino}: EQd={eqd:.6f} >= {minimo:.6f} -> {estado}")

        self._mostrar_graficos(
            resultado,
            mostrar_grafico_arbol=mostrar_grafico_arbol,
            mostrar_graficos_caminos=mostrar_graficos_caminos,
        )
        return resultado

    def experimento_custom(
        self,
        umbral: float = -1.0,
        probabilidades_por_camino: dict[str, float] | None = None,
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        """Experimento custom con objetivo selectivo y umbral en escenarios adversos.

        Definición:
        - Objetivo custom: maximizar `EQd[C0] + EQd[C1]`.
        - Restricciones de protección: `EQd[C2] >= umbral` y `EQd[C3] >= umbral`.

        Probabilidades:
        - Este experimento admite probabilidades por camino para medir KPIs
          ponderados (E[EQd], P(perdida)), aunque la estrategia custom no las
          usa en la función objetivo.
        """
        estrategia = CustomEstrategia(
            umbral=umbral,
            identificador_camino=IdentificadorCaminoPorIndice("C"),
        )

        _, resultado = self.resolver_con_estrategia(estrategia)

        if probabilidades_por_camino is None:
            probabilidades_por_camino = {
                "C0": 0.40,
                "C1": 0.30,
                "C2": 0.20,
                "C3": 0.10,
            }

        # Completa caminos no informados para que los KPIs siempre puedan
        # calcularse en cualquier número de instantes.
        probabilidades_completas = {
            f"C{i}": float(probabilidades_por_camino.get(f"C{i}", 0.0))
            for i in range(len(resultado.caminos))
        }

        suma_probs = sum(probabilidades_completas.values())
        if suma_probs <= 0.0:
            probabilidades_completas = self._probabilidades_equiprobables(resultado)
        else:
            probabilidades_completas = {
                k: (v / suma_probs) for k, v in probabilidades_completas.items()
            }

        self._imprimir_resumen(
            f"M_CUSTOM - Objetivo C0+C1 con pisos en C2/C3 (umbral={umbral:.4f})",
            resultado,
            probabilidades_completas,
        )

        print("\nVerificación de restricciones custom:")
        resumen = {f"C{i}": eqd for i, _, eqd in self._resumen_hojas(resultado)}
        print(f"  EQd[C2]={resumen['C2']:.6f} >= {umbral:.6f} -> {'OK' if resumen['C2'] >= umbral - 1e-6 else 'NO CUMPLE'}")
        print(f"  EQd[C3]={resumen['C3']:.6f} >= {umbral:.6f} -> {'OK' if resumen['C3'] >= umbral - 1e-6 else 'NO CUMPLE'}")

        self._mostrar_graficos(
            resultado,
            mostrar_grafico_arbol=mostrar_grafico_arbol,
            mostrar_graficos_caminos=mostrar_graficos_caminos,
        )
        return resultado

    def experimento_03_limite_perdida_global(
        self,
        epsilon: float = 0.0,
        cola_prob_cvar: float = 0.25,
        epsilon_relajaciones: tuple[float, ...] = (1.0, 2.0, 3.0, 4.0),
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        """Experimento M03: límite de pérdida global por escenario terminal.

        Alcance del experimento:
        - Se protege el downside extremo imponiendo un umbral global de pérdida
          sobre todas las hojas terminales: `EQd >= -epsilon`.
        - Se mantiene una función objetivo de beneficio esperado para que el
          solver siga buscando upside, pero dentro del marco de seguridad.
        - Conceptualmente responde a: "¿cuánto beneficio puedo mantener si
          obligo al sistema a no caer por debajo de una pérdida máxima?".
        - Es una formulación tipo epsilon-constraint sencilla y muy explicable
          para inversión: el parámetro `epsilon` controla explícitamente el
          riesgo extremo permitido.

        Configuración usada:
        - Probabilidades equiprobables entre caminos terminales.
        - Restricción global de pérdida: `EQd >= -epsilon` en cada hoja.
        - Si la solución sale vacía (sin operaciones), se relaja `epsilon`
          automáticamente con los valores de `epsilon_relajaciones`.
        - Métrica de cola reportada: `CVaR` sobre la cola izquierda de tamaño
          `cola_prob_cvar`, conservando el signo original de las magnitudes.

        Criterio de aceptación de M03:
        - Debe cumplirse `min(EQd) >= -epsilon` (con tolerancia numérica).
        """
        if epsilon < 0.0:
            raise ValueError("epsilon debe ser no negativo.")

        arbol = self.crear_arbol()
        # probabilidades = self._probabilidades_equiprobables_por_cantidad(
        #     len(list(arbol.hojas()))
        # )
        probabilidades = {'C0':0.4, 'C1':0.3, 'C2':0.2, 'C3':0.1}

        epsilons_a_probar = [float(epsilon)]
        for e in epsilon_relajaciones:
            ef = float(e)
            if ef >= 0.0 and ef not in epsilons_a_probar:
                epsilons_a_probar.append(ef)

        resultado = None
        epsilon_usado = None
        for e in epsilons_a_probar:
            estrategia = MaximizarEQdEsperadoConProbabilidades(
                probabilidades_por_camino=probabilidades,
                identificador_camino=IdentificadorCaminoPorIndice("C"),
                umbral_perdidas=e,
            )
            _, candidato = self.resolver_con_estrategia(estrategia)
            if self._tiene_operaciones(candidato):
                resultado = candidato
                epsilon_usado = e
                break

            if resultado is None:
                resultado = candidato
                epsilon_usado = e

        self._imprimir_resumen(
            f"M03 - Límite de pérdida global (epsilon={epsilon_usado:.4f})",
            resultado,
            probabilidades,
        )

        cvar = self._calcular_cvar(
            resultado,
            probabilidades_por_camino=probabilidades,
            cola_prob=cola_prob_cvar,
        )
        min_eqd = min(eqd for _, _, eqd in self._resumen_hojas(resultado))
        cumple = min_eqd >= (-epsilon_usado - 1e-6)

        if epsilon_usado != float(epsilon):
            print(
                "\nAviso: se relajó epsilon para evitar solución vacía. "
                f"epsilon inicial={epsilon:.6f}, epsilon usado={epsilon_usado:.6f}"
            )

        print("\nMétricas foco de M03:")
        print(f"  epsilon      = {epsilon_usado:.6f}")
        print(f"  min(EQd)     = {min_eqd:.6f}")
        print(f"  CVaR cola {cola_prob_cvar:.2f} = {cvar:.6f}")
        print(f"  Cumple umbral global: {'OK' if cumple else 'NO CUMPLE'}")

        self._mostrar_graficos(
            resultado,
            mostrar_grafico_arbol=mostrar_grafico_arbol,
            mostrar_graficos_caminos=mostrar_graficos_caminos,
        )
        return resultado

    def experimento_02_probabilidades_sesgadas_alcista(
        self,
        probabilidades: dict[str, float] | None = None,
        umbral_perdidas: float = -1.10,
        mostrar_grafico_arbol: bool = True,
        mostrar_graficos_caminos: bool = True,
    ):
        """Experimento M02: probabilidades sesgadas hacia tendencia alcista.

        Alcance del experimento:
        - Se optimiza `EQd` esperado con probabilidades no uniformes por camino.
        - Se modela un escenario de mercado con sesgo alcista:
            * C0: probabilidad alta.
            * C1, C2 ...: decrece probabilidad
            * ...
            * C16: probabilidad cbaja (no se espera que ocurra).
        - El experimento prueba la sensibilidad del optimizador a la visión de
          mercado: no cambia la física del árbol, cambia la prioridad económica
          de los escenarios.
        - Esta configuración sirve para presentación a inversión porque muestra
          cómo el modelo ajusta decisiones cuando hay convicción direccional.

        Configuración usada:
        - Probabilidades (ejemplo): C0=0.55, C1=0.20, C2=0.20, C3=0.05.
        - Umbral de pérdidas por hoja: EQd >= -2.0.

        Salidas esperadas:
        - Mayor foco en mejorar caminos de mayor peso (especialmente C0).
        - Cumplimiento de piso de downside en hojas por la restricción.
        """
        
        estrategia = MaximizarEQdEsperadoConProbabilidades(
            probabilidades_por_camino=probabilidades,
            identificador_camino=IdentificadorCaminoPorIndice("C"),
            umbral_perdidas=umbral_perdidas,
        )

        _, resultado = self.resolver_con_estrategia(estrategia)
        self._imprimir_resumen(
            "M02 - Probabilidades sesgadas alcistas",
            resultado,
            probabilidades,
        )

        # Reporte explícito de cumplimiento de umbral por camino.
        print("\nVerificación de umbral de pérdidas (EQd >= umbral):")
        for indice_camino, hoja, eqd in self._resumen_hojas(resultado):
            cumple = eqd >= umbral_perdidas - 1e-6
            estado = "OK" if cumple else "NO CUMPLE"
            print(f"  C{indice_camino}: EQd={eqd:.6f} -> {estado}")

        self._mostrar_graficos(
            resultado,
            mostrar_grafico_arbol=mostrar_grafico_arbol,
            mostrar_graficos_caminos=mostrar_graficos_caminos,
        )
        return resultado


def main():
    config = ConfigExperimentos(instantes=3)
    runner = ExperimentosTripsSolver(config)

    # resultado_custom = runner.experimento_custom(
    #     umbral=-1.0,
    #     mostrar_graficos_caminos=False,
    # )


    #runner = ExperimentosTripsSolver(ConfigExperimentos(instantes=5))
    #resultado_1 = runner.experimento_01_sistema_libre_maximizar_suma_equities(mostrar_graficos_caminos=True)
    

    runner = ExperimentosTripsSolver(ConfigExperimentos(instantes=5))
    probabilidades = {
            "C0": 0.15,
            "C1": 0.14,
            "C2": 0.12,
            "C3": 0.10,
            "C4": 0.12,
            "C5": 0.07,
            "C6": 0.08,
            "C7": 0.04,
            "C8": 0.05,
            "C9": 0.04,
            "C10": 0.03,
            "C11": 0.02,
            "C12": 0.01,
            "C13": 0.01,
            "C14": 0.01,
            "C15": 0.01
        }
    umbral_perdidas = -2.0  # EQd >= -2.0        

    resultado_2 = runner.experimento_02_probabilidades_sesgadas_alcista(
        probabilidades=probabilidades,
        umbral_perdidas=umbral_perdidas,
        mostrar_graficos_caminos=False
    )


    #resultado_3 = runner.experimento_03_limite_perdida_global(mostrar_graficos_caminos=False)
    #resultado_4 = runner.experimento_04_pisos_por_caminos_adversos(mostrar_graficos_caminos=False)
    #resultado_5 = runner.experimento_05_barrido_parametrico(mostrar_graficos_caminos=False)
    resultado_6 = runner.experimento_06_metodo_ponderado(
        mostrar_grafico_arbol=True,
        mostrar_graficos_caminos=False,
    )



    print("\n" + "=" * 78)
    print("COMPARATIVA RÁPIDA M05 vs M06")
    print("=" * 78)
    print(f"M05 puntos evaluados: {len(resultado_5['puntos'])}")
    print(f"M05 no dominados: {len(resultado_5['frontera_no_dominada'])}")
    print(f"M06 puntos evaluados: {len(resultado_6['puntos'])}")
    print(f"M06 Pareto no dominados: {len(resultado_6['pareto_no_dominado'])}")
    print(
        "M06 violaciones monotonia: "
        f"beneficio={resultado_6['violaciones_monotonia_beneficio']}, "
        f"riesgo={resultado_6['violaciones_monotonia_riesgo']}"
    )
    print(
        "Nota: los objetivos no son directamente comparables en magnitud "
        "si cambia la función objetivo (suma simple vs suma ponderada)."
    )


if __name__ == "__main__":
    main()
