# -*- coding: utf-8 -*-
"""Estrategias de optimización de TripsSolver, existentes y nuevas.

Compatible con la interfaz del proyecto: estrategia.aplicar(contexto),
contexto.lp (OR-Tools pywraplp), contexto.hojas y contexto.magnitudes.

Incluye EXACTAMENTE 8 estrategias:
  1. MaximizarEQTerminal                   [original]
  2. MaximizarEQdEsperadoConProbabilidades [original, con piso por hoja]
  3. MaximizarConEQdMinimo                 [original, pisos por camino]
  4. MaximizarBeneficioRiesgoPonderado     [original]
  5. MaximizarMediaCVaR                    [nueva]
  6. MaximizarConRestriccionProbabilistica [nueva]
  7. MaximizarPeorCamino                   [nueva]
  8. MaximizarDROProbabilidadesIntervalo   [nueva]

Se han conservado sin cambios las 4 estrategias originales y las interfaces
IdentificadorCaminoTrips / IdentificadorCaminoPorIndice. En las nuevas,
EQd se interpreta como resultado económico diferencial respecto de cero.
Es responsabilidad del integrador elegir el significado económico de EQd y
validar los parámetros de riesgo y las cotas de Big-M.

ATENCIÓN: este módulo alternativo NO reemplaza automáticamente al original.
trips_solver.py importa explícitamente lp_model.solver_trips_estrategias;
para probarlo debe cambiarse esa importación o importarse desde este módulo.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Mapping

class TripsSolverEstrategia(ABC):
    @abstractmethod
    def aplicar(self, contexto) -> None:
        raise NotImplementedError

class IdentificadorCaminoTrips(ABC):
    """Interfaz para traducir un estado terminal a un identificador de camino.

    La estrategia de probabilidades no asume una nomenclatura rígida de nodos
    terminales. En su lugar, delega la identificación del camino a esta
    interfaz, que puede mapear por índice (C0, C1, ...) o por cualquier otra
    convención de negocio.
    """

    @abstractmethod
    def identificar(self, indice_camino: int, hoja_terminal: str) -> str:
        """Devuelve el identificador lógico del camino.

        ``indice_camino`` sigue el mismo orden de ``contexto.hojas`` y por tanto
        coincide con el orden de ``resultado.caminos`` construido por TripsSolver.
        """
        raise NotImplementedError

class IdentificadorCaminoPorIndice(IdentificadorCaminoTrips):
    """Identificador por posición: camino 0 -> C0, camino 1 -> C1, etc."""

    def __init__(self, prefijo: str = "C") -> None:
        self._prefijo = prefijo

    def identificar(self, indice_camino: int, hoja_terminal: str) -> str:
        return f"{self._prefijo}{indice_camino}"

class MaximizarEQTerminal(TripsSolverEstrategia):
    """Maximiza la media de EQd en todas las hojas terminales."""

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        hojas = contexto.hojas
        # lp.Maximize(
        #     lp.Sum(contexto.magnitudes[(n, "EQd")] for n in hojas)
        #     / len(hojas)
        # )
        lp.Maximize(
            lp.Sum(contexto.magnitudes[(n, "EQd")] for n in hojas)
        )

class MaximizarEQdEsperadoConProbabilidades(TripsSolverEstrategia):
    """Maximiza EQd esperado por camino y aplica un umbral de pérdidas.

    Reglas implementadas:
      1) A cada camino terminal se le asocia una probabilidad explícita.
      2) La función objetivo es la suma ponderada de ``EQd`` en hojas.
      3) Se impone restricción de pérdida máxima en cada hoja terminal.

         Convención admitida para ``umbral_perdidas``:
         - Si llega positivo (legado): se interpreta como magnitud de pérdida
           y se aplica ``EQd >= -umbral_perdidas``.
         - Si llega negativo o cero: se interpreta como piso directo de EQd
           y se aplica ``EQd >= umbral_perdidas``.
    """

    def __init__(
        self,
        probabilidades_por_camino: Mapping[str, float],
        identificador_camino: IdentificadorCaminoTrips | None = None,
        umbral_perdidas: float = 2.0,
    ) -> None:
        self._probabilidades_por_camino = {
            str(camino): float(probabilidad)
            for camino, probabilidad in probabilidades_por_camino.items()
        }
        self._identificador_camino = (
            identificador_camino
            if identificador_camino is not None
            else IdentificadorCaminoPorIndice()
        )
        self._umbral_perdidas = float(umbral_perdidas)
        self._piso_eqd = (
            self._umbral_perdidas
            if self._umbral_perdidas <= 0.0
            else -self._umbral_perdidas
        )

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        terminos_objetivo = []

        for indice_camino, hoja in enumerate(contexto.hojas):
            id_camino = self._identificador_camino.identificar(
                indice_camino=indice_camino,
                hoja_terminal=str(hoja),
            )

            if id_camino not in self._probabilidades_por_camino:
                raise ValueError(
                    f"No hay probabilidad configurada para el camino {id_camino}."
                )

            probabilidad = self._probabilidades_por_camino[id_camino]
            if probabilidad < 0.0:
                raise ValueError(
                    f"La probabilidad del camino {id_camino} no puede ser negativa."
                )

            eqd_hoja = contexto.magnitudes[(hoja, "EQd")]
            terminos_objetivo.append(probabilidad * eqd_hoja)

            # Restricción de protección por camino terminal.
            lp.Add(eqd_hoja >= self._piso_eqd)

        lp.Maximize(lp.Sum(terminos_objetivo))

class MaximizarConEQdMinimo(TripsSolverEstrategia):
    """Maximiza EQd ponderado en caminos seleccionados con pisos mínimos.

    Esta estrategia permite desacoplar dos decisiones de negocio:
      1) Qué caminos se usan en la función objetivo.
      2) Qué caminos quedan protegidos con una restricción de EQd mínimo.

    Si se informan probabilidades por camino, la función objetivo pasa a ser
    suma ponderada: ``sum(prob(camino) * EQd(camino))`` sobre caminos objetivo.
    Si no se informan probabilidades, se usa peso 1.0 por camino (comportamiento
    equivalente al anterior).

    Ejemplo:
      - Maximizar: C0 y C1.
      - Restringir: C3 >= -10.

    El mapeo de hoja terminal a identificador lógico de camino (C0, C1, ...)
    se delega en ``IdentificadorCaminoTrips`` para no acoplar la estrategia
    a una nomenclatura concreta de nodos.
    """

    def __init__(
        self,
        caminos_objetivo: list[str],
        eqd_minimos_por_camino: Mapping[str, float],
        probabilidades_por_camino: Mapping[str, float] | None = None,
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        self._caminos_objetivo = [str(c) for c in caminos_objetivo]
        self._eqd_minimos_por_camino = {
            str(camino): float(valor_minimo)
            for camino, valor_minimo in eqd_minimos_por_camino.items()
        }
        self._probabilidades_por_camino = (
            {
                str(camino): float(probabilidad)
                for camino, probabilidad in probabilidades_por_camino.items()
            }
            if probabilidades_por_camino is not None
            else None
        )
        self._identificador_camino = (
            identificador_camino
            if identificador_camino is not None
            else IdentificadorCaminoPorIndice()
        )

        if not self._caminos_objetivo:
            raise ValueError("Debe indicar al menos un camino objetivo.")

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        eqd_por_camino = {}

        # Construye el índice lógico de caminos disponibles en el problema.
        for indice_camino, hoja in enumerate(contexto.hojas):
            id_camino = self._identificador_camino.identificar(
                indice_camino=indice_camino,
                hoja_terminal=str(hoja),
            )
            eqd_por_camino[id_camino] = contexto.magnitudes[(hoja, "EQd")]

        # Valida caminos declarados en objetivo.
        for camino in self._caminos_objetivo:
            if camino not in eqd_por_camino:
                raise ValueError(
                    f"El camino objetivo {camino} no existe en el árbol terminal."
                )

        # Valida caminos declarados para restricción mínima.
        for camino in self._eqd_minimos_por_camino.keys():
            if camino not in eqd_por_camino:
                raise ValueError(
                    f"El camino restringido {camino} no existe en el árbol terminal."
                )

        # Valida probabilidades (si se usan).
        if self._probabilidades_por_camino is not None:
            for camino in self._caminos_objetivo:
                if camino not in self._probabilidades_por_camino:
                    raise ValueError(
                        f"Falta probabilidad para el camino objetivo {camino}."
                    )
                if self._probabilidades_por_camino[camino] < 0.0:
                    raise ValueError(
                        f"La probabilidad del camino {camino} no puede ser negativa."
                    )

        # Restricciones de piso por camino (cada uno puede tener umbral distinto).
        for camino, valor_minimo in self._eqd_minimos_por_camino.items():
            lp.Add(eqd_por_camino[camino] >= valor_minimo)

        # Objetivo: suma de EQd sobre los caminos seleccionados (ponderada si
        # hay probabilidades configuradas).
        if self._probabilidades_por_camino is None:
            lp.Maximize(
                lp.Sum(eqd_por_camino[camino] for camino in self._caminos_objetivo)
            )
        else:
            lp.Maximize(
                lp.Sum(
                    self._probabilidades_por_camino[camino] * eqd_por_camino[camino]
                    for camino in self._caminos_objetivo
                )
            )

class MaximizarBeneficioRiesgoPonderado(TripsSolverEstrategia):
    """Compromiso beneficio/riesgo mediante parámetro lambda.

    Objetivo lineal:
      max  lambda * E[EQd] - (1-lambda) * E[perdida_abs]

    donde:
      E[EQd]         = sum_c p(c) * EQd(c)
      E[perdida_abs] = sum_c p(c) * L(c)
      L(c) >= -EQd(c), L(c) >= 0

    `lambda` en [0,1]:
      - 1.0 -> solo beneficio esperado.
      - 0.0 -> solo minimizar pérdida esperada absoluta.
    """

    def __init__(
        self,
        probabilidades_por_camino: Mapping[str, float],
        lambda_beneficio: float,
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        self._probabilidades_por_camino = {
            str(camino): float(probabilidad)
            for camino, probabilidad in probabilidades_por_camino.items()
        }
        self._lambda = float(lambda_beneficio)
        self._identificador_camino = (
            identificador_camino
            if identificador_camino is not None
            else IdentificadorCaminoPorIndice()
        )

        if not (0.0 <= self._lambda <= 1.0):
            raise ValueError("lambda_beneficio debe estar en [0, 1].")

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        terminos_beneficio = []
        terminos_riesgo = []

        for indice_camino, hoja in enumerate(contexto.hojas):
            id_camino = self._identificador_camino.identificar(
                indice_camino=indice_camino,
                hoja_terminal=str(hoja),
            )

            if id_camino not in self._probabilidades_por_camino:
                raise ValueError(
                    f"No hay probabilidad configurada para el camino {id_camino}."
                )

            probabilidad = self._probabilidades_por_camino[id_camino]
            if probabilidad < 0.0:
                raise ValueError(
                    f"La probabilidad del camino {id_camino} no puede ser negativa."
                )

            eqd_hoja = contexto.magnitudes[(hoja, "EQd")]
            perdida_abs = lp.NumVar(
                0.0,
                lp.infinity(),
                f"LOSSABS_{id_camino}",
            )
            lp.Add(perdida_abs >= -eqd_hoja)

            terminos_beneficio.append(probabilidad * eqd_hoja)
            terminos_riesgo.append(probabilidad * perdida_abs)

        beneficio_esperado = lp.Sum(terminos_beneficio)
        riesgo_esperado_abs = lp.Sum(terminos_riesgo)
        lp.Maximize(
            self._lambda * beneficio_esperado
            - (1.0 - self._lambda) * riesgo_esperado_abs
        )

def _datos_caminos(contexto, probabilidades, identificador):
    """Devuelve [(id_camino, EQd, probabilidad)] en orden de hojas.

    Verifica distribución completa y normalizada: evita optimizar con pesos
    que no representen una distribución de probabilidad.
    """
    import math

    if not contexto.hojas:
        raise ValueError("El árbol de TripsSolver no tiene hojas terminales.")
    datos = []
    ids = set()
    for i, hoja in enumerate(contexto.hojas):
        camino = str(identificador.identificar(i, str(hoja)))
        if camino in ids:
            raise ValueError(f"Identificador de camino duplicado: {camino}.")
        ids.add(camino)
        if camino not in probabilidades:
            raise ValueError(f"No se ha indicado la probabilidad del camino {camino}.")
        p = float(probabilidades[camino])
        if not math.isfinite(p) or not 0.0 <= p <= 1.0:
            raise ValueError(f"Probabilidad inválida para {camino}: {p}.")
        datos.append((camino, contexto.magnitudes[(hoja, "EQd")], p))
    if abs(sum(p for _, _, p in datos) - 1.0) > 1e-8:
        raise ValueError("Las probabilidades de los caminos deben sumar 1.")
    return datos


class MaximizarMediaCVaR(TripsSolverEstrategia):
    """Maximiza E[EQd] - gamma * CVaR_alpha(-EQd).

    CVaR lineal mediante eta libre y excesos u_c >= -EQd_c - eta, u_c >= 0.
    EQd se interpreta como variación de patrimonio, no patrimonio absoluto.
    gamma > 0 es el precio del riesgo; alpha en [0, 1).
    """

    def __init__(
        self,
        probabilidades_por_camino: Mapping[str, float],
        alfa: float = 0.95,
        gamma_riesgo: float = 1.0,
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        import math
        self._probabilidades = dict(probabilidades_por_camino)
        self._alfa = float(alfa)
        self._gamma = float(gamma_riesgo)
        self._identificador = identificador_camino or IdentificadorCaminoPorIndice()
        if not math.isfinite(self._alfa) or not 0 <= self._alfa < 1:
            raise ValueError("alfa debe estar en [0, 1).")
        if not math.isfinite(self._gamma) or self._gamma <= 0:
            raise ValueError("gamma_riesgo debe ser estrictamente positivo.")

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        datos = _datos_caminos(contexto, self._probabilidades, self._identificador)
        eta = lp.NumVar(-lp.infinity(), lp.infinity(), "CVaR_eta")
        exceso_ponderado = []
        for camino, eqd, p in datos:
            u = lp.NumVar(0.0, lp.infinity(), f"CVaR_exceso_{camino}")
            lp.Add(u >= -eqd - eta)
            exceso_ponderado.append(p * u)
        media = lp.Sum(p * eqd for _, eqd, p in datos)
        cvar = eta + (1.0 / (1.0 - self._alfa)) * lp.Sum(exceso_ponderado)
        lp.Maximize(media - self._gamma * cvar)


class MaximizarConRestriccionProbabilistica(TripsSolverEstrategia):
    """Maximiza E[EQd] con P(EQd < piso_eqd) <= epsilon.

    Requiere cotas inferiores *válidas* de cada EQd, para construir M_c.
    La variable binaria z_c permite dispensar el piso en un camino; la
    suma de probabilidades de tales dispensas no excede epsilon.
    Requiere backend MILP (p. ej., SCIP/CBC, no GLOP).
    """

    def __init__(
        self,
        probabilidades_por_camino: Mapping[str, float],
        piso_eqd: float,
        probabilidad_maxima_incumplimiento: float,
        cotas_inferiores_eqd_por_camino: Mapping[str, float],
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        import math
        self._probabilidades = dict(probabilidades_por_camino)
        self._piso = float(piso_eqd)
        self._epsilon = float(probabilidad_maxima_incumplimiento)
        self._cotas = dict(cotas_inferiores_eqd_por_camino)
        self._identificador = identificador_camino or IdentificadorCaminoPorIndice()
        if not math.isfinite(self._piso):
            raise ValueError("piso_eqd debe ser finito.")
        if not math.isfinite(self._epsilon) or not 0 <= self._epsilon <= 1:
            raise ValueError("probabilidad_maxima_incumplimiento debe estar en [0, 1].")

    def aplicar(self, contexto) -> None:
        import math
        lp = contexto.lp
        datos = _datos_caminos(contexto, self._probabilidades, self._identificador)
        indicadores = []
        for camino, eqd, p in datos:
            if camino not in self._cotas:
                raise ValueError(f"Falta cota inferior válida de EQd en {camino}.")
            inferior = float(self._cotas[camino])
            if not math.isfinite(inferior):
                raise ValueError(f"Cota inferior no finita en {camino}.")
            M = max(0.0, self._piso - inferior)
            z = lp.IntVar(0.0, 1.0, f"CHANCE_incumple_{camino}")
            lp.Add(eqd >= self._piso - M * z)
            indicadores.append(p * z)
        lp.Add(lp.Sum(indicadores) <= self._epsilon)
        lp.Maximize(lp.Sum(p * eqd for _, eqd, p in datos))


class MaximizarPeorCamino(TripsSolverEstrategia):
    """Maximiza el menor EQd de las hojas terminales (maximin)."""

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        if not contexto.hojas:
            raise ValueError("El árbol de TripsSolver no tiene hojas terminales.")
        peor = lp.NumVar(-lp.infinity(), lp.infinity(), "ROBUSTO_peor_EQd")
        for hoja in contexto.hojas:
            lp.Add(peor <= contexto.magnitudes[(hoja, "EQd")])
        lp.Maximize(peor)


class MaximizarDROProbabilidadesIntervalo(TripsSolverEstrategia):
    """Optimización robusta distribucional: max_x min_q SUM(q_c * EQd_c).

    Conjunto de ambigüedad: l_c <= q_c <= h_c; SUM(q_c)=1.
    Usa dual LP: max theta + SUM(l_c*a_c) - SUM(h_c*b_c),
    sujeto a EQd_c = theta + a_c - b_c, a_c,b_c >= 0.
    Una caja de probabilidades con SUM(l)<=1<=SUM(h) es no vacía.
    No se introducen productos de variables: conserva MILP.
    """

    def __init__(
        self,
        probabilidades_minimas_por_camino: Mapping[str, float],
        probabilidades_maximas_por_camino: Mapping[str, float],
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        self._minimos = dict(probabilidades_minimas_por_camino)
        self._maximos = dict(probabilidades_maximas_por_camino)
        self._identificador = identificador_camino or IdentificadorCaminoPorIndice()

    def aplicar(self, contexto) -> None:
        import math
        lp = contexto.lp
        if not contexto.hojas:
            raise ValueError("El árbol de TripsSolver no tiene hojas terminales.")
        registros = []
        vistos = set()
        for i, hoja in enumerate(contexto.hojas):
            camino = str(self._identificador.identificar(i, str(hoja)))
            if camino in vistos:
                raise ValueError(f"Identificador de camino duplicado: {camino}.")
            vistos.add(camino)
            if camino not in self._minimos or camino not in self._maximos:
                raise ValueError(f"Faltan límites de probabilidad del camino {camino}.")
            l = float(self._minimos[camino])
            h = float(self._maximos[camino])
            if not (math.isfinite(l) and math.isfinite(h) and 0 <= l <= h <= 1):
                raise ValueError(f"Intervalo de probabilidades inválido en {camino}.")
            registros.append((camino, contexto.magnitudes[(hoja, "EQd")], l, h))
        if sum(l for _, _, l, _ in registros) > 1.0 + 1e-8:
            raise ValueError("Conjunto DRO vacío: suma de mínimos > 1.")
        if sum(h for _, _, _, h in registros) < 1.0 - 1e-8:
            raise ValueError("Conjunto DRO vacío: suma de máximos < 1.")
        theta = lp.NumVar(-lp.infinity(), lp.infinity(), "DRO_theta")
        objetivo = theta
        for camino, eqd, l, h in registros:
            a = lp.NumVar(0.0, lp.infinity(), f"DRO_a_{camino}")
            b = lp.NumVar(0.0, lp.infinity(), f"DRO_b_{camino}")
            lp.Add(eqd == theta + a - b)
            objetivo += l * a - h * b
        lp.Maximize(objetivo)

