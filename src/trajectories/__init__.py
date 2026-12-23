"""Generadores deterministas de trayectorias, independientes del controlador."""

from .failure_trajectory import (
    FailureTrajectory,
    FlatFailureTrajectory,
    SteppedFailureTrajectory,
)

from .success_trajectory import (
    SuccessTrajectory,
    FlatSuccessTrajectory,
    SteppedSuccessTrajectory,
)

__all__ = [
    'FailureTrajectory', 'FlatFailureTrajectory', 'SteppedFailureTrajectory',
    'SuccessTrajectory', 'FlatSuccessTrajectory', 'SteppedSuccessTrajectory',
]
