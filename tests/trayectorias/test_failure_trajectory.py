"""Casos FT-01 a FT-21 de SPEC-08, sin dependencias de solvers."""

from collections.abc import Sequence
from decimal import Decimal
from inspect import signature
from math import isclose, isfinite
from numbers import Real
import subprocess
import sys
import unittest

from trajectories import (
    FailureTrajectory,
    FlatFailureTrajectory,
    SteppedFailureTrajectory,
)


# Los ejemplos tienen magnitudes pequeñas; 1e-12 admite el error binario
# de unas pocas operaciones float sin ocultar errores de escala o índices.
TOL = 1e-12


class TestFailureTrajectory(unittest.TestCase):
    def generators(self):
        return FlatFailureTrajectory(), SteppedFailureTrajectory(0.5)

    def create(self, generator, **changes):
        params = dict(horizon=5, lot=0.01, spread=0.00012, R=0.00100)
        params.update(changes)
        return generator.create(**params)

    def assertTrajectory(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for index, (value, reference) in enumerate(zip(actual, expected)):
            with self.subTest(index=index):
                self.assertTrue(isclose(value, reference, rel_tol=0, abs_tol=TOL),
                                (value, reference))

    def test_ft_01_abstract_base(self):
        with self.assertRaises(TypeError):
            FailureTrajectory()

    def test_ft_02_inheritance_and_signature(self):
        for generator in self.generators():
            self.assertIsInstance(generator, FailureTrajectory)
            self.assertEqual(signature(type(generator).create),
                             signature(FailureTrajectory.create))
            self.assertEqual(list(signature(generator.create).parameters),
                             ['horizon', 'lot', 'spread', 'R'])

    def test_ft_03_flat_tenth_lot(self):
        self.assertTrajectory(self.create(FlatFailureTrajectory(), lot=0.10), [-11.20] * 5)

    def test_ft_04_flat_hundredth_lot(self):
        self.assertTrajectory(self.create(FlatFailureTrajectory()), [-1.12] * 5)

    def test_ft_05_flat_other_prices_and_lot(self):
        self.assertTrajectory(self.create(FlatFailureTrajectory(), horizon=3,
                                         lot=0.02, R=0.00050, spread=0.00010), [-1.20] * 3)

    def test_ft_06_step_quarter(self):
        self.assertTrajectory(self.create(SteppedFailureTrajectory(0.25)),
                              [-1.12, -0.87, -0.62, -0.37, -0.12])

    def test_ft_07_step_half(self):
        self.assertTrajectory(self.create(SteppedFailureTrajectory(0.50)),
                              [-1.12, -0.62, -0.12, 0.38, 0.88])

    def test_ft_08_step_three_quarters(self):
        self.assertTrajectory(self.create(SteppedFailureTrajectory(0.75)),
                              [-1.12, -0.37, 0.38, 1.13, 1.88])

    def test_ft_09_step_one(self):
        self.assertTrajectory(self.create(SteppedFailureTrajectory(1.00)),
                              [-1.12, -0.12, 0.88, 1.88, 2.88])

    def test_ft_10_zero_step_is_flat(self):
        for horizon in (1, 2, 5, 10):
            with self.subTest(horizon=horizon):
                self.assertEqual(self.create(SteppedFailureTrajectory(0), horizon=horizon),
                                 self.create(FlatFailureTrajectory(), horizon=horizon))

    def test_ft_11_single_future_instant(self):
        for generator in (FlatFailureTrajectory(), *(SteppedFailureTrajectory(s)
                                                     for s in (0, 0.25, 100))):
            with self.subTest(generator=generator):
                self.assertTrajectory(self.create(generator, horizon=1), [-1.12])

    def test_ft_12_length_excludes_root(self):
        for generator in self.generators():
            for horizon in (2, 7, 10):
                with self.subTest(generator=generator, horizon=horizon):
                    result = self.create(generator, horizon=horizon)
                    self.assertEqual(len(result), horizon)
                    self.assertTrajectory(result[:1], [-1.12])

    def test_ft_13_first_floor_increments_and_no_saturation(self):
        first = self.create(FlatFailureTrajectory())[0]
        for horizon in (5, 7, 10):
            for step in (0.25, 0.5, 0.75, 1):
                with self.subTest(horizon=horizon, step=step):
                    values = self.create(SteppedFailureTrajectory(step), horizon=horizon)
                    self.assertEqual(values[0], first)
                    self.assertTrajectory([b - a for a, b in zip(values, values[1:])],
                                          [step] * (horizon - 1))
                    self.assertTrajectory(values[-1:], [first + (horizon - 1) * step])
                    if (horizon - 1) * step > -first:
                        self.assertGreater(values[-1], 0)

    def test_ft_14_zero_spread(self):
        for generator in self.generators():
            self.assertTrajectory(self.create(generator, spread=0)[:1], [-1])

    def test_ft_15_zero_adverse_move(self):
        for generator in self.generators():
            self.assertTrajectory(self.create(generator, R=0)[:1], [-0.12])

    def test_ft_16_zero_reference_loss(self):
        for changes in (dict(lot=0), dict(R=0, spread=0), dict(lot=0, R=0, spread=0)):
            with self.subTest(changes=changes):
                self.assertTrajectory(self.create(FlatFailureTrajectory(), **changes), [0] * 5)
                self.assertTrajectory(self.create(SteppedFailureTrajectory(0.5), **changes),
                                      [0, 0.5, 1, 1.5, 2])

    def test_ft_17_invalid_horizon(self):
        for generator in self.generators():
            for value, error in ((0, ValueError), (-1, ValueError), (2.5, TypeError),
                                 (True, TypeError), (False, TypeError), ('5', TypeError),
                                 (None, TypeError), (2.0, TypeError)):
                with self.subTest(generator=generator, horizon=value):
                    with self.assertRaises(error):
                        self.create(generator, horizon=value)

    def invalid_numbers(self):
        for value in (-1, float('nan'), float('inf'), -float('inf'),
                      Decimal('-0.1'), Decimal('NaN'), Decimal('sNaN'),
                      Decimal('Infinity'), Decimal('-Infinity'), 10 ** 400,
                      Decimal('1e400')):
            yield value, ValueError
        for value in (True, False, '0.1', None, 1j, [], {}, object()):
            yield value, TypeError

    def test_ft_18_invalid_create_parameters(self):
        for generator in self.generators():
            for name in ('lot', 'spread', 'R'):
                for value, error in self.invalid_numbers():
                    with self.subTest(generator=generator, parameter=name, value=value):
                        with self.assertRaises(error):
                            self.create(generator, **{name: value})

    def test_ft_19_invalid_or_missing_step(self):
        with self.assertRaises(TypeError):
            SteppedFailureTrajectory()
        for value, error in self.invalid_numbers():
            with self.subTest(step=value):
                with self.assertRaises(error):
                    SteppedFailureTrajectory(value)

    def test_ft_20_independent_calls_and_results(self):
        for generator in self.generators():
            params = dict(horizon=5, lot=Decimal('0.01'), spread=Decimal('0.00012'),
                          R=Decimal('0.001'))
            original_params = params.copy()
            previous = generator.create(**params)
            snapshot = previous[:]
            for changes in (dict(horizon=2), dict(lot=0.1), dict(spread=0), dict(R=0)):
                with self.subTest(generator=generator, changes=changes):
                    generator.create(**(params | changes))
                    self.assertEqual(previous, snapshot)
                    repeated = generator.create(**params)
                    self.assertEqual(repeated, snapshot)
                    self.assertIsNot(repeated, previous)
            previous[0] = 999
            self.assertEqual(generator.create(**params), snapshot)
            self.assertEqual(params, original_params)

    def test_ft_21_solver_numeric_contract_without_solver(self):
        for generator in self.generators():
            result = self.create(generator)
            self.assertIsInstance(result, list)
            self.assertIsInstance(result, Sequence)
            self.assertEqual(len(result), 5)
            for value in result:
                self.assertIsInstance(value, float)
                self.assertIsInstance(value, Real)
                self.assertTrue(isfinite(value))
            self.assertTrajectory(result[:1], [-1.12])

    def test_decimal_and_mixed_numeric_inputs(self):
        for lot in (0.01, Decimal('0.01')):
            for spread in (0.00012, Decimal('0.00012')):
                for R in (0.001, Decimal('0.001')):
                    with self.subTest(lot=lot, spread=spread, R=R):
                        self.assertTrajectory(self.create(SteppedFailureTrajectory(Decimal('0.5')),
                                                         lot=lot, spread=spread, R=R),
                                              [-1.12, -0.62, -0.12, 0.38, 0.88])

    def test_overflow_of_initial_floor_or_steps_is_explicit(self):
        for generator in self.generators():
            for changes in (dict(R=1e308, spread=1e308), dict(lot=1e308),
                            dict(R=1e308, lot=0)):
                with self.subTest(generator=generator, changes=changes):
                    with self.assertRaises(ValueError):
                        self.create(generator, **changes)
        with self.assertRaises(ValueError):
            self.create(SteppedFailureTrajectory(1e308), horizon=3)

    def test_import_and_generation_do_not_load_project_or_solver_dependencies(self):
        code = """
import sys
from trajectories import FlatFailureTrajectory, SteppedFailureTrajectory
FlatFailureTrajectory().create(2, 0.01, 0.00012, 0.001)
SteppedFailureTrajectory(0.5).create(2, 0.01, 0.00012, 0.001)
for name in sys.modules:
    assert name.split('.')[0] not in {
        'lp_model', 'ortools', 'back_test', 'drawing', 'mcpa', 'market'
    }, name
"""
        result = subprocess.run([sys.executable, '-B', '-c', code],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
