
from abc import ABC, abstractmethod
from typing import List, Any, Optional

from market.price import Price
from market.position import Position


class CalculadorTrayectoriaBase(ABC):
    """
    Interfaz abstracta para el cálculo de la trayectoria de equity.

    El calculador no conoce n_horizonte: lo recibe en cada llamada
    a calcular() desde el ControladorMPC, que es el dueño único
    del horizonte de predicción.

    Cada implementación declara a qué escenario se aplica su trayectoria
    mediante la propiedad escenario ('a' = acierto, 'f' = fallo).
    ControladorMPC valida en construcción que la trayectoria sea
    compatible con la estrategia LP activa.
    """

    @abstractmethod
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
        Calcula la trayectoria para el horizonte actual.

        Parameters
        ----------
        eq_real         : Equity real en k=0 según Market.
        instante        : Índice temporal actual.
        n_horizonte     : Número de instantes futuros del horizonte.
        precios_acierto : Lista de Price (k=1..N) para el escenario de acierto.
        precios_fallo   : Lista de Price (k=1..N) para el escenario de fallo.
        precio_actual   : Precio spot actual (Price) en k=0.
        open_trades     : Lista de Position abiertas en k=0 (cada una tiene pl(price) -> Decimal).

        Returns
        -------
        Lista de n_horizonte valores [tray_1, ..., tray_N].
        """
        pass

    