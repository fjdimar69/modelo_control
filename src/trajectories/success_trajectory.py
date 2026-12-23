"""Suelos de equity de acierto en puntos de cotización por lotes (SPEC-009).

R y spread entran en precio; step ya se expresa en equity. Se reutilizan
la escala y las validaciones de fallo sin modificar esa jerarquía.
"""

from abc import ABC, abstractmethod

from .failure_trajectory import FailureTrajectory, Numeric, _QUOTE_POINT


class SuccessTrajectory(ABC):
    """Base abstracta de generadores deterministas de suelos de acierto.

    Cada llamada devuelve una lista nueva de float para k=1..horizon,
    sin k=0 ni None. La estrategia decide si utiliza el suelo generado.
    No representa EQ calculado ni garantiza factibilidad.
    """

    @abstractmethod
    def create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]:
        """Genera N suelos con lot en lotes y spread/R en unidades de precio.

        horizon debe ser un int positivo, sin booleanos. lot, spread y R
        deben ser reales o Decimal, finitos y no negativos; se convierten
        a float. TypeError indica tipo incompatible; ValueError indica
        valor fuera de dominio o resultado no representable como float finito.
        """
        raise NotImplementedError

    @staticmethod
    def _validate_horizon(horizon: int) -> None:
        FailureTrajectory._validate_horizon(horizon)

    @staticmethod
    def _nonnegative_float(name: str, value: Numeric) -> float:
        return FailureTrajectory._nonnegative_float(name, value)

    @staticmethod
    def _finite_result(value: float) -> float:
        return FailureTrajectory._finite_result(value)

    def _initial_floor(self, lot: Numeric, spread: Numeric, R: Numeric) -> float:
        """Calcula ((R - spread) / q) * lot con la escala existente.

        Descuenta el spread una sola vez; conserva cero y valores negativos.
        No añade BN, posiciones anteriores ni comisiones adicionales.
        """
        lot_value = self._nonnegative_float('lot', lot)
        spread_value = self._nonnegative_float('spread', spread)
        range_value = self._nonnegative_float('R', R)
        return self._finite_result(((range_value - spread_value) / _QUOTE_POINT) * lot_value)


class FlatSuccessTrajectory(SuccessTrajectory):
    """Suelo constante Ta[k] = Ta[1] para k=1..N, incluso si es negativo."""

    def create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]:
        """Devuelve N copias del suelo inicial; parámetros según la clase base."""
        self._validate_horizon(horizon)
        initial = self._initial_floor(lot, spread, R)
        return [initial] * horizon


class SteppedSuccessTrajectory(SuccessTrajectory):
    """Suelo Ta[k] = Ta[1] + (k-1)*step, sin saturación al pasar por cero.

    step es obligatorio, finito y no negativo, en unidades de equity.
    Se convierte a float al construir; step=0 reproduce la trayectoria plana.
    """

    def __init__(self, step: Numeric) -> None:
        self._step = self._nonnegative_float('step', step)

    def create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]:
        """Devuelve N suelos; el primer incremento corresponde a k=2."""
        self._validate_horizon(horizon)
        initial = self._initial_floor(lot, spread, R)
        return [self._finite_result(initial + index * self._step) for index in range(horizon)]
