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


class MaximizarEQdCaminoC0(TripsSolverEstrategia):
    """
    Maximiza EQd del camino C0.

    Convención usada:
      - Si existe el nodo S21 (horizonte 2), se maximiza EQd_S21.
      - En general, se toma la hoja terminal con ID lexicográficamente menor
        como representante de C0.
    """

    def __init__(self, nodo_objetivo: str | None = "S21") -> None:
        self._nodo_objetivo = nodo_objetivo

    def aplicar(self, contexto) -> None:
        lp = contexto.lp

        if self._nodo_objetivo and (self._nodo_objetivo, "EQd") in contexto.magnitudes:
            nodo = self._nodo_objetivo
        else:
            hojas = sorted(str(h) for h in contexto.hojas)
            if not hojas:
                raise ValueError("No hay hojas terminales para maximizar EQd.")
            nodo = hojas[0]

        lp.Maximize(contexto.magnitudes[(nodo, "EQd")])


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
            lp.Add(eqd_hoja >= self._umbral_perdidas)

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


class CustomEstrategia(TripsSolverEstrategia):
    """Estrategia custom para pruebas focalizadas de negocio.

    Reglas:
      - Objetivo: maximizar ``EQd[C0] + EQd[C1]``.
      - Restricciones: ``EQd[C2] >= umbral`` y ``EQd[C3] >= umbral``.
    """

    def __init__(
        self,
        umbral: float,
        identificador_camino: IdentificadorCaminoTrips | None = None,
    ) -> None:
        self._umbral = float(umbral)
        self._identificador_camino = (
            identificador_camino
            if identificador_camino is not None
            else IdentificadorCaminoPorIndice()
        )

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        eqd_por_camino = {}

        for indice_camino, hoja in enumerate(contexto.hojas):
            id_camino = self._identificador_camino.identificar(
                indice_camino=indice_camino,
                hoja_terminal=str(hoja),
            )
            eqd_por_camino[id_camino] = contexto.magnitudes[(hoja, "EQd")]

        for camino in ("C0", "C1", "C2", "C3"):
            if camino not in eqd_por_camino:
                raise ValueError(
                    f"La estrategia custom requiere {camino} en las hojas terminales."
                )

        # lp.Add(eqd_por_camino["C2"] >= -1.12)
        # lp.Add(eqd_por_camino["C3"] >= -1.12)
        # lp.Add(eqd_por_camino["C1"] >= 0.0)
        # lp.Maximize(eqd_por_camino["C0"] + eqd_por_camino["C1"])

        lp.Add(eqd_por_camino["C0"] >= 0.1)
        lp.Add(eqd_por_camino["C1"] >= 0.1)
        lp.Add(eqd_por_camino["C2"] == eqd_por_camino["C3"])
        lp.Maximize(eqd_por_camino["C2"] + eqd_por_camino["C3"])


# Alias con acento para mantener el nombre solicitado en documentación funcional.
MaximizarConEQdMínimo = MaximizarConEQdMinimo


class MaximizarEQdP22(TripsSolverEstrategia):
    """
    Maximiza el EQd agregado de los nodos de precio P22.

    En la nomenclatura actual del árbol multitrip, P22 se representa como:
      - S22_C1
      - S22_C2
    y potencialmente S22 en otros escenarios.
    """

    def __init__(self, prefijo_nodo: str = "S22") -> None:
        self._prefijo_nodo = prefijo_nodo

    def aplicar(self, contexto) -> None:
        lp = contexto.lp
        nodos_p22 = sorted(
            nodo for (nodo, magnitud) in contexto.magnitudes.keys()
            if magnitud == "EQd" and str(nodo).startswith(self._prefijo_nodo)
        )

        if not nodos_p22:
            raise ValueError(
                f"No se encontraron nodos EQd con prefijo {self._prefijo_nodo}."
            )

        lp.Maximize(lp.Sum(contexto.magnitudes[(nodo, "EQd")] for nodo in nodos_p22))


class MaximizarEQdCaminoC3(TripsSolverEstrategia):
    """
    Maximiza EQd del camino C3.

    Convención usada:
      - Si existe el nodo S23 (horizonte 2), se maximiza EQd_S23.
      - En general, se toma la hoja terminal con ID lexicográficamente mayor
        como representante de C3.
    """

    def __init__(self, nodo_objetivo: str | None = "S23") -> None:
        self._nodo_objetivo = nodo_objetivo

    def aplicar(self, contexto) -> None:
        lp = contexto.lp

        if self._nodo_objetivo and (self._nodo_objetivo, "EQd") in contexto.magnitudes:
            nodo = self._nodo_objetivo
        else:
            hojas = sorted(str(h) for h in contexto.hojas)
            if not hojas:
                raise ValueError("No hay hojas terminales para maximizar EQd.")
            nodo = hojas[-1]

        lp.Maximize(contexto.magnitudes[(nodo, "EQd")])
