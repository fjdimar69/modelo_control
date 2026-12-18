
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from ortools.linear_solver import pywraplp


@dataclass(frozen=True)
class OperacionTrip:
    tipo: str
    posicion: str
    lotes: float
    precio: Decimal


@dataclass
class ResultadoNodoTrip:
    id: str
    padre: str | None
    instante: int
    nombre_precio: str
    bid: Decimal
    ask: Decimal
    magnitudes: dict[str, float]
    operaciones: list[OperacionTrip] = field(default_factory=list)


@dataclass
class ResultadoTrips:
    nodos: dict[str, ResultadoNodoTrip]
    caminos: list[list[str]]
    objetivo: float
    estado: int


@dataclass
class ContextoTrips:
    lp: Any
    nodos: list[str]
    hojas: list[str]
    aperturas: dict
    cierres: dict
    magnitudes: dict
    inventario_final: dict


class TripsSolverEstrategia:
    def aplicar(self, contexto: ContextoTrips) -> None:
        raise NotImplementedError


class MaximizarEQTerminal(TripsSolverEstrategia):
    def aplicar(self, contexto: ContextoTrips) -> None:
        lp = contexto.lp
        hojas = contexto.hojas
        lp.Maximize(
            lp.Sum(contexto.magnitudes[(n, "EQd")] for n in hojas)
            / len(hojas)
        )


class TripsSolver:
    """
    Modelo MILP sobre un Arbol.

    Se espera:
      arbol.raiz                  -> Nodo o id
      arbol.nodos                 -> iterable o dict de Nodo
      arbol.padre(id)             -> Nodo, id o None
      arbol.hojas()               -> iterable de Nodo o id

    Nodo: id, instante, precio.bid, precio.ask
          y opcionalmente nombre_precio.

    Market: positions_open, bn_acumulado.
    Las cantidades se discretizan en pasos de 0.01 lotes.
    """

    def __init__(
        self,
        arbol,
        market=None,
        estrategia: TripsSolverEstrategia | None = None,
        lots_max: float = 0.1,
        lote_paso: float = 0.01,
        pip_size: Decimal = Decimal("0.00001"),
        solver_name: str = "SCIP",
        usar_nombres_variables: bool = True,
    ):
        self.arbol = arbol
        self.market = market
        self.estrategia = estrategia or MaximizarEQTerminal()
        self.lots_max = float(lots_max)
        self.lote_paso = float(lote_paso)
        self.pip_size = Decimal(pip_size)
        self.solver_name = solver_name
        self.usar_nombres_variables = bool(usar_nombres_variables)

        if self.lote_paso <= 0 or self.lots_max <= 0:
            raise ValueError("Los lotes deben ser positivos")

        self.max_unidades = self._unidades(self.lots_max)

    def _unidades(self, lotes: float) -> int:
        n = round(float(lotes) / self.lote_paso)
        if abs(n * self.lote_paso - float(lotes)) > 1e-7:
            raise ValueError(
                f"{lotes} lotes no es múltiplo de {self.lote_paso}"
            )
        return int(n)

    @staticmethod
    def _id(nodo_o_id) -> str:
        return str(getattr(nodo_o_id, "id", nodo_o_id))

    @staticmethod
    def _lado_sigla(lado: str) -> str:
        if lado == "buy":
            return "C"
        if lado == "sell":
            return "V"
        raise ValueError(f"Lado no reconocido: {lado}")

    def _nombre_apertura(self, lado: str, nodo: str) -> str:
        if not self.usar_nombres_variables:
            return ""
        return f"{self._lado_sigla(lado)}_{nodo}"

    def _nombre_cierre(self, nodo_cierre: str, key: tuple[str, str, str]) -> str:
        if not self.usar_nombres_variables:
            return ""

        tipo, origen, lado = key
        if tipo == "new":
            nodo_origen = origen
        elif tipo == "past":
            nodo_origen = f"PAST{origen}"
        else:
            nodo_origen = str(origen)

        return f"{self._lado_sigla(lado)}_{nodo_origen}-{nodo_cierre}"

    def _nombre_magnitud(self, nombre: str, nodo: str) -> str:
        if not self.usar_nombres_variables:
            return ""
        return f"{nombre}_{nodo}"

    def _coeficiente(self, lado: str, apertura: Decimal, precio) -> float:
        """
        Beneficio en pips de una unidad discreta de lotes.
        BUY se valora a bid; SELL se valora a ask.
        """
        if lado == "buy":
            diferencia = Decimal(str(precio.bid)) - apertura
        else:
            diferencia = apertura - Decimal(str(precio.ask))

        return float(diferencia / self.pip_size) * self.lote_paso

    def solve(self, verbose: bool = False) -> ResultadoTrips:
        lp = pywraplp.Solver.CreateSolver(self.solver_name)
        if lp is None:
            raise RuntimeError(
                f"OR-Tools no dispone del solver {self.solver_name}"
            )

        if verbose:
            lp.EnableOutput()

        origen_nodos = self.arbol.nodos
        iterable = (
            origen_nodos.values()
            if isinstance(origen_nodos, dict)
            else origen_nodos
        )
        objetos = {self._id(n): n for n in iterable}

        raiz = self._id(self.arbol.raiz)
        if raiz not in objetos:
            raise ValueError("La raíz no aparece en arbol.nodos")

        padres = {}
        for nid in objetos:
            if nid == raiz:
                padres[nid] = None
            else:
                padre = self.arbol.padre(nid)
                if padre is None:
                    raise ValueError(f"El nodo {nid} no tiene padre")
                padres[nid] = self._id(padre)

        rutas = {}
        for nid in objetos:
            ruta = []
            actual = nid
            visitados = set()

            while actual is not None:
                if actual in visitados or actual not in objetos:
                    raise ValueError("Árbol con ciclo o padre inexistente")
                visitados.add(actual)
                ruta.append(actual)
                actual = padres[actual]

            rutas[nid] = list(reversed(ruta))
            if rutas[nid][0] != raiz:
                raise ValueError("Árbol desconectado")

        orden = sorted(
            objetos,
            key=lambda n: (len(rutas[n]), n),
        )

        hojas = [self._id(n) for n in self.arbol.hojas()]
        if not hojas:
            raise ValueError("El árbol no tiene hojas")

        posiciones = {}
        market_posiciones = (
            list(self.market.positions_open)
            if self.market is not None
            else []
        )

        # Posiciones existentes al iniciar la optimización.
        for i, pos in enumerate(market_posiciones):
            tipo = type(pos).__name__.lower()
            if "buy" in tipo or "compra" in tipo:
                lado = "buy"
            elif "sell" in tipo or "venta" in tipo:
                lado = "sell"
            else:
                raise TypeError(
                    f"Tipo de posición de Market no reconocido: {tipo}"
                )

            key = ("past", str(i), lado)
            posiciones[key] = {
                "lado": lado,
                "apertura": Decimal(str(pos.open)),
                "origen": None,
                "unidades": self._unidades(pos.lots_open),
                "nombre": f"pasada:{pos.ticket}",
            }

        # Cada nodo puede abrir una compra y una venta.
        aperturas = {}
        for nid in orden:
            for lado in ("buy", "sell"):
                aperturas[(nid, lado)] = lp.IntVar(
                    0, self.max_unidades, self._nombre_apertura(lado, nid)
                )
                key = ("new", nid, lado)
                precio = objetos[nid].precio
                posiciones[key] = {
                    "lado": lado,
                    "apertura": Decimal(
                        str(precio.ask if lado == "buy" else precio.bid)
                    ),
                    "origen": nid,
                    "unidades": None,
                    "nombre": f"{lado}@{nid}",
                }

        cierres = {}
        magnitudes = {}
        inventario_final = {}
        cero = lp.Sum([])

        bn_inicial = float(
            self.market.bn_acumulado
            if self.market is not None
            else 0.0
        )

        for nid in orden:
            nodo = objetos[nid]
            ruta = rutas[nid]
            anteriores = ruta[:-1]

            pl_antes = []
            pl_despues = []
            bn_incrementos = []

            # Posiciones que ya estaban abiertas antes de este nodo.
            for key, info in posiciones.items():
                origen = info["origen"]

                if origen is not None and origen not in anteriores:
                    continue

                if origen is None:
                    disponible = info["unidades"]
                    max_cierre = info["unidades"]
                else:
                    disponible = aperturas[(origen, info["lado"])]
                    max_cierre = self.max_unidades

                for ancestro in anteriores:
                    if (ancestro, key) in cierres:
                        disponible -= cierres[(ancestro, key)]

                cierre = lp.IntVar(
                    0,
                    max_cierre,
                    self._nombre_cierre(nid, key),
                )
                lp.Add(cierre <= disponible)
                cierres[(nid, key)] = cierre

                restante = disponible - cierre
                inventario_final[(nid, key)] = restante

                coef = self._coeficiente(
                    info["lado"], info["apertura"], nodo.precio
                )
                pl_antes.append(coef * disponible)
                pl_despues.append(coef * restante)
                bn_incrementos.append(coef * cierre)

            # Las aperturas del nodo afectan a PLd, no a PLa.
            for lado in ("buy", "sell"):
                key = ("new", nid, lado)
                unidades = aperturas[(nid, lado)]
                inventario_final[(nid, key)] = unidades

                coef = self._coeficiente(
                    lado, posiciones[key]["apertura"], nodo.precio
                )
                pl_despues.append(coef * unidades)

            for nombre in ("PLa", "PLd", "delta_BN", "BN", "EQa", "EQd"):
                magnitudes[(nid, nombre)] = lp.NumVar(
                    -lp.infinity(),
                    lp.infinity(),
                    self._nombre_magnitud(nombre, nid),
                )

            m = lambda nombre: magnitudes[(nid, nombre)]

            lp.Add(m("PLa") == lp.Sum(pl_antes))
            lp.Add(m("PLd") == lp.Sum(pl_despues))
            lp.Add(m("delta_BN") == lp.Sum(bn_incrementos))

            padre = padres[nid]
            bn_previo = (
                bn_inicial
                if padre is None
                else magnitudes[(padre, "BN")]
            )

            lp.Add(m("BN") == bn_previo + m("delta_BN"))
            lp.Add(m("EQa") == bn_previo + m("PLa"))
            lp.Add(m("EQd") == m("BN") + m("PLd"))

        contexto = ContextoTrips(
            lp=lp,
            nodos=orden,
            hojas=hojas,
            aperturas=aperturas,
            cierres=cierres,
            magnitudes=magnitudes,
            inventario_final=inventario_final,
        )

        self.estrategia.aplicar(contexto)

        estado = lp.Solve()
        if estado not in (
            pywraplp.Solver.OPTIMAL,
            pywraplp.Solver.FEASIBLE,
        ):
            raise RuntimeError(f"No se encontró solución. Estado: {estado}")

        resultado_nodos = {}
        tolerancia = 1e-7

        for nid in orden:
            nodo = objetos[nid]
            precio = nodo.precio
            operaciones = []

            for lado in ("buy", "sell"):
                unidades = aperturas[(nid, lado)].solution_value()
                lotes = unidades * self.lote_paso
                if lotes > tolerancia:
                    operaciones.append(
                        OperacionTrip(
                            tipo=f"ABRIR_{lado.upper()}",
                            posicion=f"{lado}@{nid}",
                            lotes=round(lotes, 8),
                            precio=Decimal(
                                str(
                                    precio.ask
                                    if lado == "buy"
                                    else precio.bid
                                )
                            ),
                        )
                    )

            for (n_cierre, key), variable in cierres.items():
                if n_cierre != nid:
                    continue

                lotes = variable.solution_value() * self.lote_paso
                if lotes <= tolerancia:
                    continue

                info = posiciones[key]
                precio_cierre = (
                    precio.bid
                    if info["lado"] == "buy"
                    else precio.ask
                )
                operaciones.append(
                    OperacionTrip(
                        tipo=f"CERRAR_{info['lado'].upper()}",
                        posicion=info["nombre"],
                        lotes=round(lotes, 8),
                        precio=Decimal(str(precio_cierre)),
                    )
                )

            valores = {
                nombre: magnitudes[(nid, nombre)].solution_value()
                for nombre in (
                    "PLa", "PLd", "delta_BN", "BN", "EQa", "EQd"
                )
            }

            resultado_nodos[nid] = ResultadoNodoTrip(
                id=nid,
                padre=padres[nid],
                instante=int(nodo.instante),
                nombre_precio=str(
                    getattr(nodo, "nombre_precio", nid)
                ),
                bid=Decimal(str(precio.bid)),
                ask=Decimal(str(precio.ask)),
                magnitudes=valores,
                operaciones=operaciones,
            )

        return ResultadoTrips(
            nodos=resultado_nodos,
            caminos=[rutas[h] for h in hojas],
            objetivo=lp.Objective().Value(),
            estado=estado,
        )

