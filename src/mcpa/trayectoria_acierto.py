from typing import List, Optional

from market.price import Price
from market.position import Position

from mcpa.trayectoria_base import CalculadorTrayectoriaBase


class TrayectoriaAcierto(CalculadorTrayectoriaBase):
    """
    Trayectoria de acierto con escalón adaptativo.

    Alias semántico de TrayectoriaEscalonAdaptativo con offset_escalones=0.

        tray[k] = eq_real + k * escalon_actual

    Compatible con EstrategiaMaximinFallo (escenario='a').

    Parameters
    ----------
    escalon_base   : Escalón nominal de arranque.
    escalon_min    : Suelo mínimo del escalón.
    escalon_max    : Techo máximo del escalón.
    factor_subida  : Multiplicador del escalón cuando se acierta (> 1).
    factor_bajada  : Multiplicador del escalón cuando se falla  (< 1).
    """

    def __init__(
        self,
        escalon_base: float = 0.88,
        escalon_min: float = 0.10,
        escalon_max: float = 2.00,
        factor_subida: float = 1.2,
        factor_bajada: float = 0.8,
    ):
        self._escalon_base=escalon_base
        self._escalon_min=escalon_min
        self._escalon_max=escalon_max
        self._factor_subida=factor_subida
        self._factor_bajada=factor_bajada
        self._offset_escalones=0
        self._escenario='a'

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
        Calcula la trayectoria adaptando el escalón por acierto/fallo.

        Parameters
        ----------
        eq_real     : Equity real en k=0 según Market (incluye bn_acumulado).
        instante    : Índice temporal actual.
        n_horizonte : Número de instantes futuros del horizonte.

        Returns
        -------
        Lista de n_horizonte valores [tray_1, ..., tray_N] en términos absolutos.
        """
        return [
            round(eq_real + k * self._escalon_base, 2)
            for k in range(1, n_horizonte + 1)
        ]
