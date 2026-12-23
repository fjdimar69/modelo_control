"""Suelos de equity de fallo en puntos de cotización multiplicados por lotes.

SPEC-08: spread y R se reciben en precio; step ya se expresa en equity.
La escala reproduce la de las posiciones existentes sin importar el solver.
"""

from abc import ABC, abstractmethod
from decimal import Decimal
from math import isfinite
from numbers import Real
from typing import Union


Numeric = Union[Real, Decimal]
_QUOTE_POINT = 0.00001


class FailureTrajectory(ABC):
    """Base abstracta de generadores sin estado entre llamadas a create.

    Cada resultado es una lista nueva de float para k=1..horizon, sin k=0.
    El suelo es una entrada de control; no predice EQf ni asegura factibilidad.
    """

    @abstractmethod
    def create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]:
        """Genera N suelos con lot en lotes y spread/R en unidades de precio.

        horizon debe ser un int positivo. Los otros argumentos deben ser
        números reales finitos no negativos (también se acepta Decimal).
        Se rechazan booleanos y texto. TypeError indica tipo incompatible;
        ValueError indica valor fuera de dominio o desbordamiento float.
        """
        raise NotImplementedError

    @staticmethod
    def _validate_horizon(horizon: int) -> None:
        if isinstance(horizon, bool) or not isinstance(horizon, int):
            raise TypeError('horizon debe ser un entero positivo, no booleano.')
        if horizon <= 0:
            raise ValueError('horizon debe ser mayor que cero.')

    @staticmethod
    def _nonnegative_float(name: str, value: Numeric) -> float:
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise TypeError(f'{name} debe ser un número real, no booleano.')
        # Comprobar Decimal antes de convertir evita InvalidOperation con sNaN
        # y detecta negativos incluso si su magnitud subdesborda en float.
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError(f'{name} debe ser finito y no negativo.')
        if value < 0:
            raise ValueError(f'{name} debe ser finito y no negativo.')
        try:
            converted = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f'{name} debe ser representable como float finito.') from exc
        if not isfinite(converted):
            raise ValueError(f'{name} debe ser finito y no negativo.')
        return converted

    @staticmethod
    def _finite_result(value: float) -> float:
        if not isfinite(value):
            raise ValueError('El cálculo de la trayectoria excede el rango de float finito.')
        return value

    def _initial_floor(self, lot: Numeric, spread: Numeric, R: Numeric) -> float:
        """Calcula -((R + spread) / q) * lot, con q=0.00001 de precio.

        Conversión centralizada conforme al plan aprobado: common no expone
        un conversor y las posiciones existentes usan esta misma escala.
        """
        lot_value = self._nonnegative_float('lot', lot)
        spread_value = self._nonnegative_float('spread', spread)
        range_value = self._nonnegative_float('R', R)
        return self._finite_result(-((range_value + spread_value) / _QUOTE_POINT) * lot_value)


class FlatFailureTrajectory(FailureTrajectory):
    """Suelo constante Tf[k] = Tf[1] para k=1..N, incluso si es negativo."""

    def create(self, horizon: int, lot: Numeric, spread: Numeric, R: Numeric) -> list[float]:
        """Devuelve N copias del suelo inicial; parámetros según la clase base."""
        self._validate_horizon(horizon)
        initial = self._initial_floor(lot, spread, R)
        return [initial] * horizon


class SteppedFailureTrajectory(FailureTrajectory):
    """Suelo Tf[k] = Tf[1] + (k-1)*step, sin saturación al pasar por cero.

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
