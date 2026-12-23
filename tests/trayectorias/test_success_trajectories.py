"""SPEC-009: ST-01 a ST-23, sin solvers, mercado ni backtest."""

from collections.abc import Sequence
from decimal import Decimal
from inspect import signature
from math import isclose, isfinite
from numbers import Real
import subprocess
import sys
import unittest

from trajectories import (
    FailureTrajectory, FlatFailureTrajectory, SteppedFailureTrajectory,
    SuccessTrajectory, FlatSuccessTrajectory, SteppedSuccessTrajectory,
)


# Misma tolerancia que fallo: solo admite residuos binarios de los ejemplos.
TOL = 1e-12


class TestSuccessTrajectories(unittest.TestCase):
    def generators(self):
        return FlatSuccessTrajectory(), SteppedSuccessTrajectory(0.5)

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

    def test_st_01_abstract_base(self):
        with self.assertRaises(TypeError):
            SuccessTrajectory()

    def test_st_02_inheritance_and_signatures_match_failure(self):
        for cls in (SuccessTrajectory, FlatSuccessTrajectory, SteppedSuccessTrajectory):
            self.assertEqual(signature(cls.create), signature(FailureTrajectory.create))
        for generator in self.generators():
            self.assertIsInstance(generator, SuccessTrajectory)
            self.assertNotIsInstance(generator, FailureTrajectory)
        self.assertEqual(signature(SteppedSuccessTrajectory), signature(SteppedFailureTrajectory))
        self.assertEqual(signature(FlatSuccessTrajectory), signature(FlatFailureTrajectory))

    def test_st_03_flat_reference(self):
        self.assertTrajectory(self.create(FlatSuccessTrajectory()), [0.88] * 5)

    def test_st_04_flat_tenth_lot(self):
        self.assertTrajectory(self.create(FlatSuccessTrajectory(), lot=0.10), [8.80] * 5)

    def test_st_05_flat_other_prices_and_lot(self):
        self.assertTrajectory(self.create(FlatSuccessTrajectory(), horizon=3, lot=0.02,
                                         R=0.00050, spread=0.00010), [0.80] * 3)

    def test_st_06_step_quarter(self):
        self.assertTrajectory(self.create(SteppedSuccessTrajectory(0.25)),
                              [0.88, 1.13, 1.38, 1.63, 1.88])

    def test_st_07_step_half(self):
        self.assertTrajectory(self.create(SteppedSuccessTrajectory(0.50)),
                              [0.88, 1.38, 1.88, 2.38, 2.88])

    def test_st_08_step_one(self):
        self.assertTrajectory(self.create(SteppedSuccessTrajectory(1.00)),
                              [0.88, 1.88, 2.88, 3.88, 4.88])

    def test_st_09_zero_step_is_flat(self):
        for horizon in (1, 2, 5, 10):
            with self.subTest(horizon=horizon):
                self.assertEqual(self.create(SteppedSuccessTrajectory(0), horizon=horizon),
                                 self.create(FlatSuccessTrajectory(), horizon=horizon))

    def test_st_10_single_instant(self):
        for generator in (FlatSuccessTrajectory(), *(SteppedSuccessTrajectory(s)
                                                     for s in (0, 0.25, 100))):
            with self.subTest(generator=generator):
                self.assertTrajectory(self.create(generator, horizon=1), [0.88])

    def test_st_11_exact_length_without_root(self):
        for generator in self.generators():
            for horizon in (2, 7, 10):
                with self.subTest(generator=generator, horizon=horizon):
                    result = self.create(generator, horizon=horizon)
                    self.assertEqual(len(result), horizon)
                    self.assertTrajectory(result[:1], [0.88])

    def test_st_12_first_floor_and_constant_increments(self):
        first = self.create(FlatSuccessTrajectory())[0]
        for horizon in (2, 7, 10):
            for step in (0.25, 0.5, 1):
                with self.subTest(horizon=horizon, step=step):
                    values = self.create(SteppedSuccessTrajectory(step), horizon=horizon)
                    self.assertEqual(values[0], first)
                    self.assertTrajectory([b - a for a, b in zip(values, values[1:])],
                                          [step] * (horizon - 1))

    def test_st_13_zero_spread(self):
        for generator in self.generators():
            self.assertTrajectory(self.create(generator, spread=0)[:1], [1.00])

    def test_st_14_move_equals_spread(self):
        self.assertTrajectory(self.create(FlatSuccessTrajectory(), R=0.00012), [0] * 5)
        self.assertTrajectory(self.create(SteppedSuccessTrajectory(0.5), R=0.00012),
                              [0, 0.5, 1, 1.5, 2])

    def test_st_15_move_below_spread_preserves_sign(self):
        self.assertTrajectory(self.create(FlatSuccessTrajectory(), R=0.00010), [-0.02] * 5)
        self.assertTrajectory(self.create(SteppedSuccessTrajectory(0.01), R=0.00010),
                              [-0.02, -0.01, 0, 0.01, 0.02])

    def test_st_16_zero_move(self):
        for generator in self.generators():
            self.assertTrajectory(self.create(generator, R=0)[:1], [-0.12])

    def test_st_17_zero_lot_or_prices(self):
        for changes in (dict(lot=0), dict(R=0, spread=0), dict(lot=0, R=0, spread=0)):
            with self.subTest(changes=changes):
                self.assertTrajectory(self.create(FlatSuccessTrajectory(), **changes), [0] * 5)
                self.assertTrajectory(self.create(SteppedSuccessTrajectory(0.5), **changes),
                                      [0, 0.5, 1, 1.5, 2])

    def test_st_18_invalid_horizon(self):
        for generator in self.generators():
            for value, error in ((0, ValueError), (-1, ValueError), (2.5, TypeError),
                                 (True, TypeError), (False, TypeError), ('5', TypeError),
                                 (None, TypeError), (2.0, TypeError)):
                with self.subTest(generator=generator, horizon=value):
                    with self.assertRaises(error):
                        self.create(generator, horizon=value)

    def invalid_numbers(self):
        for value in (-1, float('nan'), float('inf'), -float('inf'), Decimal('-0.1'),
                      Decimal('-1e-400'), Decimal('NaN'), Decimal('sNaN'),
                      Decimal('Infinity'), Decimal('-Infinity'), 10 ** 400, Decimal('1e400')):
            yield value, ValueError
        for value in (True, False, '0.1', None, 1j, [], {}, object()):
            yield value, TypeError

    def test_st_19_invalid_create_parameters(self):
        for generator in self.generators():
            for name in ('lot', 'spread', 'R'):
                for value, error in self.invalid_numbers():
                    with self.subTest(generator=generator, parameter=name, value=value):
                        with self.assertRaises(error):
                            self.create(generator, **{name: value})

    def test_st_20_invalid_or_missing_step(self):
        with self.assertRaises(TypeError):
            SteppedSuccessTrajectory()
        for value, error in self.invalid_numbers():
            with self.subTest(step=value):
                with self.assertRaises(error):
                    SteppedSuccessTrajectory(value)

    def test_st_21_independent_calls_and_results(self):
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

    def test_st_22_numeric_contract_without_solver(self):
        for generator in self.generators():
            values = self.create(generator)
            self.assertIsInstance(values, list)
            self.assertIsInstance(values, Sequence)
            self.assertEqual(len(values), 5)
            for value in values:
                self.assertIsInstance(value, float)
                self.assertIsInstance(value, Real)
                self.assertTrue(isfinite(value))

    def test_st_23_success_is_not_negative_failure(self):
        success = self.create(FlatSuccessTrajectory())
        failure = self.create(FlatFailureTrajectory())
        self.assertTrajectory(success, [0.88] * 5)
        self.assertTrajectory(failure, [-1.12] * 5)
        self.assertFalse(isclose(success[0], -failure[0], rel_tol=0, abs_tol=TOL))

    def test_decimal_and_mixed_numeric_inputs(self):
        for lot in (0.01, Decimal('0.01')):
            for spread in (0.00012, Decimal('0.00012')):
                for R in (0.001, Decimal('0.001')):
                    with self.subTest(lot=lot, spread=spread, R=R):
                        self.assertTrajectory(self.create(SteppedSuccessTrajectory(Decimal('0.5')),
                                                         lot=lot, spread=spread, R=R),
                                              [0.88, 1.38, 1.88, 2.38, 2.88])

    def test_overflow_is_explicit(self):
        for generator in self.generators():
            for changes in (dict(R=1e308), dict(spread=1e308), dict(lot=1e308)):
                with self.subTest(generator=generator, changes=changes):
                    with self.assertRaises(ValueError):
                        self.create(generator, **changes)
        with self.assertRaises(ValueError):
            self.create(SteppedSuccessTrajectory(1e308), horizon=3)

    def test_import_and_generation_do_not_load_external_project_dependencies(self):
        code = """
import sys
from trajectories import FlatSuccessTrajectory, SteppedSuccessTrajectory
FlatSuccessTrajectory().create(2, 0.01, 0.00012, 0.001)
SteppedSuccessTrajectory(0.5).create(2, 0.01, 0.00012, 0.001)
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
