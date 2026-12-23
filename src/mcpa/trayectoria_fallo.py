
from typing import List, Optional

from market.price import Price
from market.position import Position
from mcpa.trayectoria_base import CalculadorTrayectoriaBase


class TrayectoriaFallo(CalculadorTrayectoriaBase):
    """
    Trayectoria centrada en el equity real que comienza un escalón por debajo
    y luego sube en pasos constantes.

    Parámetros:
    - escalon : magnitud del paso (float).
    - escenario: 'a' o 'f' (por compatibilidad con la API).
    """
    def __init__(self, escalon: float = 1.0, escenario: str = 'f') -> None:
        self._escalon = float(escalon)
        self._escenario = escenario

    def calcular(
        self,
        eq_real: float,
        instante: int,
        n_horizonte: int,
        precios_acierto: List[Price],
        precios_fallo: List[Price],
        precio_actual: Price,
        open_trades: Optional[List[Position]] = None,
    ) -> List[float]:
        """
        Calcula y devuelve una lista de n_horizonte valores siguiendo la regla:
            inicio = eq_real - escalon
            secuencia aritmética con diferencia = escalon

        Devuelve valores redondeados a 4 decimales.

        Nota: recibe `precios_acierto`, `precios_fallo`, `precio_actual` y `open_trades`
        por compatibilidad con la API; en esta implementación simple no se usan.
        """
        if n_horizonte <= 0:
            return []

        inicio = float(eq_real) - self._escalon
        return [round(inicio + i * self._escalon, 4) for i in range(n_horizonte)]

    @property
    def escenario(self) -> str:
        """Escenario asociado ('a' o 'f')."""
        return self._escenario


class TrayectoriaFalloPropuesta(CalculadorTrayectoriaBase):
    """Suelos absolutos de fallo relativos al equity real actual.

    Desplazamientos: -1.12 en k=1, -0.24 en k=2 y cero desde k=3.
    eq_real ya incluye BN y PL: no se vuelven a valorar las posiciones.
    Los parámetros numéricos históricos del constructor se conservan por
    compatibilidad, pero no intervienen en esta regla de desplazamientos fijos.
    Se conserva su conversión a float y la validación histórica de gamma.
    """

    def __init__(
        self,
        escalon_user: float = 6.0,
        gamma: float = 0.5,
        lotes_max: float = 0.1,
        range_price: float = 0.00100,
        spread: float = 0.00012,
        pip_size: float = 0.00001,
        escenario: str = 'f',
    ) -> None:
        self._escalon_user = float(escalon_user)
        self._gamma = float(gamma)
        self._lotes_max = float(lotes_max)
        self._range_price = float(range_price)
        self._spread = float(spread)
        self._pip_size = float(pip_size)
        self._escenario = escenario

        if not (0.0 < self._gamma <= 1.0):
            raise ValueError("gamma debe estar en (0, 1].")

    @property
    def escenario(self) -> str:
        return self._escenario

    def calcular(
        self,
        eq_real: float,
        instante: int,
        n_horizonte: int,
        precios_acierto: List[Price],
        precios_fallo: List[Price],
        precio_actual: Price,
        open_trades: Optional[List[Position]] = None,
    ) -> List[float]:
        """Devuelve eq_real más el desplazamiento de cada instante futuro.

        Para N<5 devuelve el prefijo; para N>5 mantiene eq_real desde k=3.
        Redondea a cuatro decimales. N<=0 devuelve una lista vacía.
        Precios, instante y posiciones se reciben por compatibilidad y no se
        usan ni modifican. Las posiciones ya están incluidas en eq_real.
        """
        if n_horizonte <= 0:
            return []

        equity = float(eq_real)
        desplazamientos = (-1.12, -0.24)
        return [
            round(equity + (desplazamientos[i] if i < 2 else 0.0), 4)
            for i in range(n_horizonte)
        ]
