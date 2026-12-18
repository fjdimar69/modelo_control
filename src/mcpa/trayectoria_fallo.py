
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
    """
    Trayectoria centrada en el equity real, creciente y calibrada al riesgo
    máximo por paso (range bar + spread).

    Implementación del primer punto de la propuesta:
      Trayectoria[0] (aplicada en k=1) = PLOpeFallok - PerdidaMaxima

    Donde:
      - PLOpeFallok: valoración de las posiciones abiertas revaluadas
                     al precio_fallo en k=1.
      - PerdidaMaxima: pérdida (valor negativo) de una operación abierta al
                       lote máximo cuyo movimiento adverso es el máximo esperado.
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
        """
        Devuelve una lista de n_horizonte valores crecientes.

        Cálculo específico para tray[0]:
          - Se calcula PLOpeFallok valorando `open_trades` a precio_fallo k=1.
          - PerdidaMaxima = - max_loss_unit  (valor negativo).
          - tray[0] = PLOpeFallok - PerdidaMaxima  (aplica en k=1).

        Fallbacks:
          - Si precios_fallo vacío: usa precio_actual.
          - Si open_trades es None: usa eq_real como aproximación de PLOpeFallok.
        """
        if n_horizonte <= 0:
            return []

        # Calcular pérdida máxima en pips y en unidades (pips·lotes)
        max_loss_pips = (self._range_price + self._spread) / self._pip_size
        max_loss_unit = self._lotes_max * max_loss_pips

        # Perdida máxima como valor negativo (ej. -11.2)
        perdida_maxima = -max_loss_unit

        # Determinar precio_fallo para k=1 (Price)
        if precios_fallo and len(precios_fallo) >= 1:
            precio_fallo_k1 = precios_fallo[0]
        else:
            precio_fallo_k1 = precio_actual

        # Valorar posiciones abiertas al escenario fallo usando Position.pl(price: Price)
        if open_trades:
                plo_pe_fallo = sum(float(pos.pl(precio_fallo_k1)) for pos in open_trades)
                plo_pe_fallo += perdida_maxima
        else:
            # Si no se proporcionan trades, aproximamos con eq_real (conservador)
            plo_pe_fallo = float(eq_real) + perdida_maxima

        # Trayectoria en k=1 (tray[0] de la lista resultante)
        tray0 = plo_pe_fallo
        tray0 = round(tray0, 2)

        # Construir el resto de la trayectoria usando la lógica previa
        esc0 = max(self._escalon_user, 0.5 * max_loss_unit)
        delta = self._gamma * max_loss_unit
        inicio = float(eq_real) - esc0

        trajectory = [tray0]
        for i in range(1, n_horizonte):
            trajectory.append(round(inicio + i * delta, 4))

        return trajectory