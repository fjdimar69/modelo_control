# -*- coding: utf-8 -*-
"""Experimentos comparables de las ocho estrategias de TripsSolver.

Ubicación prevista: <raíz_proyecto>/experiments/new_experiments_trips_solver.py
Ejecución, desde la raíz del proyecto:
    python experiments/new_experiments_trips_solver.py --todos
    python experiments/new_experiments_trips_solver.py --experimento 5

Cada experimento utiliza 5 instantes, el mismo árbol, el mismo mercado vacío,
los mismos lotajes y la misma distribución de 16 caminos. Se muestran los KPIs
por pantalla y, salvo SHOW_PLOTS=0, el mapa/árbol de cada solución.

Requiere lp_model/new_solver_trips_estrategias.py (archivo facilitado antes,
renombrado por el usuario) y las dependencias habituales del proyecto.

NOTA: los parámetros de riesgo aquí utilizados son hipótesis experimentales,
no niveles de riesgo recomendados para operar en real.
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Callable

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

MOSTRAR_GRAFICOS = os.getenv("SHOW_PLOTS", "1").strip().lower() in {
    "1", "true", "yes", "si", "sí",
}
if not MOSTRAR_GRAFICOS:
    os.environ.setdefault("MPLBACKEND", "Agg")

from common.price import Price
from lp_model.new_solver_trips_estrategias import (
    IdentificadorCaminoPorIndice,
    MaximizarBeneficioRiesgoPonderado,
    MaximizarConEQdMinimo,
    MaximizarConRestriccionProbabilistica,
    MaximizarDROProbabilidadesIntervalo,
    MaximizarEQTerminal,
    MaximizarEQdEsperadoConProbabilidades,
    MaximizarMediaCVaR,
    MaximizarPeorCamino,
)
from lp_model.trips_solver import TripsSolver
from market.market import Market
from tree.datos_multitrip import DatosMultitrip
from tree.generador_multitrip import GeneradorMultitrip


PROBABILIDADES = {
    "C0": 0.15, "C1": 0.14, "C2": 0.12, "C3": 0.10,
    "C4": 0.12, "C5": 0.07, "C6": 0.08, "C7": 0.04,
    "C8": 0.05, "C9": 0.04, "C10": 0.03, "C11": 0.02,
    "C12": 0.01, "C13": 0.01, "C14": 0.01, "C15": 0.01,
}


@dataclass(frozen=True)
class ConfigExperimentos:
    instantes: int = 5
    precio_inicial: Price = Price(Decimal("1.25000"), Decimal("1.25012"))
    incremento: Decimal = Decimal("0.00100")
    lots_max: float = 0.10
    lote_paso: float = 0.01
    pip_size: Decimal = Decimal("0.00001")

    # Parámetros experimentales, en unidades de EQd del solver.
    piso_esperado: float = -2.0
    piso_selectivo: float = -2.0
    lambda_beneficio: float = 0.6
    alfa_cvar: float = 0.80  # Cola adversa del 20 %, adecuada para 16 caminos.
    gamma_cvar: float = 0.5
    piso_probabilistico: float = -2.0
    epsilon_probabilistico: float = 0.15
    radio_intervalos_dro: float = 0.02
    cola_kpi_cvar: float = 0.20


class ExperimentosTripsSolver:
    """Ocho experimentos independientes con datos de entrada comunes."""

    def __init__(self, config: ConfigExperimentos | None = None):
        self.config = config or ConfigExperimentos()
        if self.config.instantes != 5:
            raise ValueError("Para esta comparativa instantes debe ser exactamente 5.")
        if set(PROBABILIDADES) != {f"C{i}" for i in range(16)}:
            raise ValueError("Deben existir las probabilidades C0..C15.")
        if any(p < 0 for p in PROBABILIDADES.values()):
            raise ValueError("No se admiten probabilidades negativas.")
        if abs(sum(PROBABILIDADES.values()) - 1.0) > 1e-10:
            raise ValueError("Las probabilidades deben sumar 1.")
        self.probabilidades = dict(PROBABILIDADES)
        self.identificador = IdentificadorCaminoPorIndice("C")
        self._resultados: dict[int, object] = {}

    def crear_arbol(self):
        datos = DatosMultitrip(
            precio_inicial=self.config.precio_inicial,
            horizonte=self.config.instantes - 1,
            incremento=self.config.incremento,
        )
        arbol = GeneradorMultitrip().generar(datos)
        arbol.validar()
        cantidad = len(list(arbol.hojas()))
        if cantidad != len(self.probabilidades):
            raise AssertionError(
                f"Se esperaban 16 caminos, pero el árbol contiene {cantidad}."
            )
        return arbol

    def resolver_con_estrategia(self, estrategia, arbol=None):
        # Se construye un solver y un Market nuevos en cada ejecución.
        arbol = arbol if arbol is not None else self.crear_arbol()
        solver = TripsSolver(
            arbol=arbol,
            market=Market(),
            estrategia=estrategia,
            lots_max=self.config.lots_max,
            lote_paso=self.config.lote_paso,
            pip_size=self.config.pip_size,
        )
        resultado = solver.solve()
        if len(resultado.caminos) != 16:
            raise AssertionError("La solución no tiene 16 caminos.")
        return arbol, resultado

    @staticmethod
    def _eqd_hojas(resultado):
        return {
            f"C{i}": float(resultado.nodos[camino[-1]].magnitudes["EQd"])
            for i, camino in enumerate(resultado.caminos)
        }

    def _calcular_kpis(self, resultado):
        eqd = self._eqd_hojas(resultado)
        p = self.probabilidades
        esperado = sum(p[c] * v for c, v in eqd.items())
        peor = min(eqd.values())
        mejor = max(eqd.values())
        prob_perdida = sum(p[c] for c, v in eqd.items() if v < -1e-9)
        downside_abs = sum(p[c] * max(-v, 0.0) for c, v in eqd.items())
        # CVaR de EQd terminal (cola izquierda), con el signo de EQd.
        cola = self.config.cola_kpi_cvar
        restante = cola
        acumulado = 0.0
        for c, v in sorted(eqd.items(), key=lambda par: par[1]):
            masa = min(restante, p[c])
            acumulado += masa * v
            restante -= masa
            if restante <= 1e-12:
                break
        cvar_eqd = acumulado / cola
        return {
            "E_EQd": esperado,
            "min_EQd": peor,
            "max_EQd": mejor,
            "P_perdida": prob_perdida,
            "downside_abs": downside_abs,
            "CVaR_EQd": cvar_eqd,
            "CVaR_perdidas": -cvar_eqd,
        }

    @staticmethod
    def _hay_operaciones(resultado):
        return any(bool(nodo.operaciones) for nodo in resultado.nodos.values())

    def _imprimir_resultado(self, numero: int, nombre: str, resultado):
        kpis = self._calcular_kpis(resultado)
        print("\n" + "=" * 82)
        print(f"ESTRATEGIA {numero:02d} - {nombre}")
        print("=" * 82)
        print(f"Instantes: {self.config.instantes} | Caminos: {len(resultado.caminos)} "
              f"| Nodos: {len(resultado.nodos)}")
        print(f"Objetivo (propio de estrategia): {resultado.objetivo:.6f}")
        print(f"E[EQd]:               {kpis['E_EQd']:12.6f}")
        print(f"Mínimo EQd:           {kpis['min_EQd']:12.6f}")
        print(f"Máximo EQd:           {kpis['max_EQd']:12.6f}")
        print(f"P(EQd < 0):           {kpis['P_perdida']:12.6%}")
        print(f"Downside esperado:    {kpis['downside_abs']:12.6f}")
        print(f"CVaR EQd (peor 20%): {kpis['CVaR_EQd']:12.6f}")
        print(f"CVaR pérdidas:        {kpis['CVaR_perdidas']:12.6f}")
        print(f"Hay operaciones:      {'Sí' if self._hay_operaciones(resultado) else 'No'}")
        print("\nEQd terminal por camino (distribución común):")
        for c, valor in self._eqd_hojas(resultado).items():
            print(f"  {c:>3}: p={self.probabilidades[c]:.2f} | EQd={valor:12.6f}")
        return kpis

    @staticmethod
    def _mostrar_grafico_mapa(resultado):
        try:
            import matplotlib.pyplot as plt
            from drawing.dibujador_trips import DibujadorTrips
        except ImportError as exc:
            print(f"AVISO: no se puede dibujar el mapa: {exc}")
            return
        dibujador = DibujadorTrips(
            font_precio=13, font_magnitud=13, font_posicion=6, font_cierre=6,
        )
        fig = dibujador.dibujar_arbol(resultado, mostrar=False)
        if MOSTRAR_GRAFICOS:
            plt.show(block=True)
        plt.close(fig)

    def _ejecutar(self, numero: int, nombre: str, estrategia, arbol=None):
        _, resultado = self.resolver_con_estrategia(estrategia, arbol=arbol)
        self._imprimir_resultado(numero, nombre, resultado)
        print("\nMapa completo del árbol de decisiones:")
        self._mostrar_grafico_mapa(resultado)
        self._resultados[numero] = resultado
        return resultado

    def _cota_inferior_global_eqd(self, arbol):
        """Cota inferior demostrablemente conservadora para Market() vacío.

        En cada uno de los cinco nodos de una ruta pueden abrirse a lo sumo
        `lots_max` lotes BUY y `lots_max` lotes SELL (dos posiciones).
        Cada posición contribuye a EQd terminal por un precio de cierre o
        valoración terminal. El módulo de esa contribución es menor o igual
        que lots_max * (máximo precio del árbol - mínimo precio del árbol)
        dividido entre pip_size. Se suman 2*instantes posiciones.

        Es una cota muy conservadora (Big-M potencialmente débil) pero válida
        para el árbol, sin posiciones previas ni BN inicial distinto de cero.
        """
        nodos = arbol.nodos
        iterable = nodos.values() if isinstance(nodos, dict) else nodos
        precios = [p for nodo in iterable for p in (nodo.precio.bid, nodo.precio.ask)]
        if not precios:
            raise ValueError("Árbol sin precios.")
        amplitud_pips = (max(precios) - min(precios)) / self.config.pip_size
        return -float(amplitud_pips) * self.config.lots_max * 2 * self.config.instantes

    # -------------------- UNA FUNCIÓN POR ESTRATEGIA --------------------

    def experimento_01_eq_terminal(self):
        """Objetivo: suma de EQd terminal, sin ponderar probabilidades."""
        return self._ejecutar(1, "MaximizarEQTerminal", MaximizarEQTerminal())

    def experimento_02_eqd_esperado_con_probabilidades(self):
        """Beneficio esperado, con piso de EQd en TODAS las hojas."""
        estrategia = MaximizarEQdEsperadoConProbabilidades(
            probabilidades_por_camino=self.probabilidades,
            identificador_camino=self.identificador,
            umbral_perdidas=self.config.piso_esperado,
        )
        return self._ejecutar(2, "MaximizarEQdEsperadoConProbabilidades", estrategia)

    def experimento_03_con_eqd_minimo(self):
        """Objetivo selectivo C0 y C1, con pisos explícitos para cada camino."""
        pisos = {c: self.config.piso_selectivo for c in self.probabilidades}
        estrategia = MaximizarConEQdMinimo(
            caminos_objetivo=["C0", "C1"],
            eqd_minimos_por_camino=pisos,
            probabilidades_por_camino=self.probabilidades,
            identificador_camino=self.identificador,
        )
        return self._ejecutar(3, "MaximizarConEQdMinimo", estrategia)

    def experimento_04_beneficio_riesgo_ponderado(self):
        """Compromiso entre E[EQd] y downside esperado."""
        estrategia = MaximizarBeneficioRiesgoPonderado(
            probabilidades_por_camino=self.probabilidades,
            lambda_beneficio=self.config.lambda_beneficio,
            identificador_camino=self.identificador,
        )
        return self._ejecutar(4, "MaximizarBeneficioRiesgoPonderado", estrategia)

    def experimento_05_media_cvar(self):
        """Beneficio esperado menos penalización del CVaR de las pérdidas."""
        estrategia = MaximizarMediaCVaR(
            probabilidades_por_camino=self.probabilidades,
            alfa=self.config.alfa_cvar,
            gamma_riesgo=self.config.gamma_cvar,
            identificador_camino=self.identificador,
        )
        return self._ejecutar(5, "MaximizarMediaCVaR", estrategia)

    def experimento_06_restriccion_probabilistica(self):
        """P(EQd < piso) <= epsilon. Big-M obtenido del árbol y lotaje."""
        arbol = self.crear_arbol()
        inferior = self._cota_inferior_global_eqd(arbol)
        cotas = {c: inferior for c in self.probabilidades}
        print(f"Cota conservadora de EQd por camino para Big-M: {inferior:.6f}")
        print("Nota: la cota es segura pero puede ser amplia; revisar rendimiento SCIP.")
        estrategia = MaximizarConRestriccionProbabilistica(
            probabilidades_por_camino=self.probabilidades,
            piso_eqd=self.config.piso_probabilistico,
            probabilidad_maxima_incumplimiento=self.config.epsilon_probabilistico,
            cotas_inferiores_eqd_por_camino=cotas,
            identificador_camino=self.identificador,
        )
        resultado = self._ejecutar(6, "MaximizarConRestriccionProbabilistica", estrategia, arbol)
        eqd = self._eqd_hojas(resultado)
        prob_incumplimiento = sum(
            self.probabilidades[c]
            for c, valor in eqd.items()
            if valor < self.config.piso_probabilistico - 1e-6
        )
        print(f"P(EQd < {self.config.piso_probabilistico:.3f}) = "
              f"{prob_incumplimiento:.4%}; máximo = "
              f"{self.config.epsilon_probabilistico:.4%}")
        if prob_incumplimiento > self.config.epsilon_probabilistico + 1e-6:
            raise AssertionError("La solución incumple la restricción probabilística.")
        return resultado

    def experimento_07_peor_camino(self):
        """Maximiza el menor EQd terminal; el objetivo no usa probabilidades."""
        return self._ejecutar(7, "MaximizarPeorCamino", MaximizarPeorCamino())

    def experimento_08_dro_probabilidades_intervalo(self):
        """Distribución adversa con cada probabilidad en un intervalo [l, h]."""
        radio = self.config.radio_intervalos_dro
        if radio < 0:
            raise ValueError("radio_intervalos_dro no puede ser negativo.")
        minimos = {c: max(0.0, p - radio) for c, p in self.probabilidades.items()}
        maximos = {c: min(1.0, p + radio) for c, p in self.probabilidades.items()}
        estrategia = MaximizarDROProbabilidadesIntervalo(
            probabilidades_minimas_por_camino=minimos,
            probabilidades_maximas_por_camino=maximos,
            identificador_camino=self.identificador,
        )
        return self._ejecutar(8, "MaximizarDROProbabilidadesIntervalo", estrategia)

    def ejecutar_todos(self):
        """Ejecuta los ocho casos, cada uno con mapa y KPIs; muestra comparativa."""
        experimentos: tuple[Callable[[], object], ...] = (
            self.experimento_01_eq_terminal,
            self.experimento_02_eqd_esperado_con_probabilidades,
            self.experimento_03_con_eqd_minimo,
            self.experimento_04_beneficio_riesgo_ponderado,
            self.experimento_05_media_cvar,
            self.experimento_06_restriccion_probabilistica,
            self.experimento_07_peor_camino,
            self.experimento_08_dro_probabilidades_intervalo,
        )
        for experimento in experimentos:
            experimento()
        print("\n" + "=" * 100)
        print("COMPARATIVA FINAL: 5 INSTANTES / MISMAS 16 PROBABILIDADES")
        print("=" * 100)
        print(f"{'#':>2} {'E[EQd]':>12} {'min(EQd)':>12} {'P(perd)':>10} "
              f"{'downside':>12} {'CVaR_EQd':>12}")
        for numero in range(1, 9):
            k = self._calcular_kpis(self._resultados[numero])
            print(f"{numero:2d} {k['E_EQd']:12.5f} {k['min_EQd']:12.5f} "
                  f"{k['P_perdida']:10.2%} {k['downside_abs']:12.5f} "
                  f"{k['CVaR_EQd']:12.5f}")
        print("Las magnitudes de la función objetivo NO son comparables entre estrategias; "
              "los KPIs sí lo son.")
        return dict(self._resultados)

def main():

    EJECUTAR_TODOS = True
    EXPERIMENTOS_SELECCIONADOS = (5,)

    runner = ExperimentosTripsSolver(ConfigExperimentos(instantes=5))

    if EJECUTAR_TODOS:
        runner.ejecutar_todos()
        return

    metodos = {
        1: runner.experimento_01_eq_terminal,
        2: runner.experimento_02_eqd_esperado_con_probabilidades,
        3: runner.experimento_03_con_eqd_minimo,
        4: runner.experimento_04_beneficio_riesgo_ponderado,
        5: runner.experimento_05_media_cvar,
        6: runner.experimento_06_restriccion_probabilistica,
        7: runner.experimento_07_peor_camino,
        8: runner.experimento_08_dro_probabilidades_intervalo,
    }

    if not EXPERIMENTOS_SELECCIONADOS:
        raise ValueError("Selecciona al menos un experimento (1 a 8).")

    for numero in dict.fromkeys(EXPERIMENTOS_SELECCIONADOS):
        if numero not in metodos:
            raise ValueError(f"Experimento {numero} inválido.")
        metodos[numero]()


if __name__ == "__main__":
    main()
