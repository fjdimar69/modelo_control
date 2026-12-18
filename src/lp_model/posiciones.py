from abc import abstractmethod
from decimal import Decimal
from ortools.linear_solver import pywraplp

from common.price import Price


class Posicion:

    def __init__(self, ticket: int):
        self._ticket = ticket
        self._var = None
        self._open = Decimal(0)
        self._lots_max = 0.1
        self._point = 0.00001

    @property
    def ticket(self):
        return self._ticket

    @property
    def var(self):
        return self._var

    @property
    def lots_max(self):
        return self._lots_max

    @property
    def open(self):
        return self._open

    @abstractmethod
    def pl(self, precio: Price):
        pass

    def discretizar(self, solver):
        if self._lots_max <= 0:
            raise ValueError("lots_max debe ser un número positivo.")

        num_divisiones = int(round(self._lots_max / 0.01)) + 1
        yc0 = [solver.BoolVar(name='') for i in range(num_divisiones)]
        solver.Add(self._var == solver.Sum([i * 0.01 * yc0[i] for i in range(num_divisiones)]))
        solver.Add(solver.Sum(yc0) == 1)


class Compra(Posicion):
    def __init__(self, ticket, name, open: Price, solver):
        super().__init__(ticket)
        self._open = open.ask
        self._var = solver.NumVar(0.0, float(self._lots_max), name)
        self.discretizar(solver)

    def pl(self, precio: Price):
        return self._var * (float(precio.bid - self._open) / self._point)


class Venta(Posicion):
    def __init__(self, ticket, name, open: Price, solver):
        super().__init__(ticket)
        self._open = open.bid
        self._var = solver.NumVar(0.0, float(self._lots_max), name)
        self.discretizar(solver)

    def pl(self, precio: Price):
        return self._var * (float(self._open - precio.ask) / self._point)


class CompraPasada:
    """
    Posición de compra ya abierta antes del instante 0.
    Los lotes son una constante (no variable LP): el solver solo decide
    cuántos lotes cerrar en cada instante futuro.
    """

    def __init__(self, ticket: int, name: str, open_ask: Decimal, lotes: float):
        self._ticket = ticket
        self._name = name
        self._open = open_ask
        self._lotes = lotes
        self._point = 0.00001

    @property
    def ticket(self) -> int:
        return self._ticket

    @property
    def name(self) -> str:
        return self._name

    @property
    def open(self) -> Decimal:
        return self._open

    @property
    def lots_max(self) -> float:
        return self._lotes

    @property
    def var(self):
        return None

    def pl(self, precio: Price) -> float:
        return self._lotes * (float(precio.bid - self._open) / self._point)


class VentaPasada:
    """
    Posición de venta ya abierta antes del instante 0.
    Los lotes son una constante (no variable LP): el solver solo decide
    cuántos lotes cerrar en cada instante futuro.
    """

    def __init__(self, ticket: int, name: str, open_bid: Decimal, lotes: float):
        self._ticket = ticket
        self._name = name
        self._open = open_bid
        self._lotes = lotes
        self._point = 0.00001

    @property
    def ticket(self) -> int:
        return self._ticket

    @property
    def name(self) -> str:
        return self._name

    @property
    def open(self) -> Decimal:
        return self._open

    @property
    def lots_max(self) -> float:
        return self._lotes

    @property
    def var(self):
        return None

    def pl(self, precio: Price) -> float:
        return self._lotes * (float(self._open - precio.ask) / self._point)


class CerrarCompra(Posicion):
    """
    Cierre parcial o total de una Compra o CompraPasada.
    Duck typing: solo necesita .ticket, .lots_max y .open.
    """

    def __init__(self, compra, name: str, solver):
        super().__init__(compra.ticket)
        self._lots_max = compra.lots_max
        self._var = solver.NumVar(0.0, float(self._lots_max), name)
        self._compra = compra
        self.discretizar(solver)

    def pl(self, precio: Price):
        return self._var * (float(precio.bid - self._compra.open) / self._point)


class CerrarVenta(Posicion):
    """
    Cierre parcial o total de una Venta o VentaPasada.
    Duck typing: solo necesita .ticket, .lots_max y .open.
    """

    def __init__(self, venta, name: str, solver):
        super().__init__(venta.ticket)
        self._lots_max = venta.lots_max
        self._var = solver.NumVar(0.0, float(self._lots_max), name)
        self._venta = venta
        self.discretizar(solver)

    def pl(self, precio: Price):
        return self._var * (float(self._venta.open - precio.ask) / self._point)
