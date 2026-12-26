from decimal import Decimal as D
import unittest

from market import Price
from predict_ia.predictor_fijo import PredictorFijo


class TestPredictorFijo(unittest.TestCase):
    def test_bt_t01_alcista_bajista_mixto(self):
        for patron, offsets in (
            (['SUBE'] * 5, [1, 2, 3, 4, 5]),
            (['BAJA'] * 5, [-1, -2, -3, -4, -5]),
            (['SUBE', 'BAJA', 'BAJA', 'SUBE', 'SUBE'], [1, 0, -1, 0, 1]),
        ):
            with self.subTest(patron=patron):
                predictor = PredictorFijo(patron, D('.00100'), D('.00012'))
                precios = predictor.predecir([], Price(D('1.25'), D('1.25012')), 5)
                self.assertEqual(len(precios), 5)
                self.assertEqual([p.bid for p in precios],
                                 [D('1.25') + d * D('.001') for d in offsets])
                self.assertTrue(all(isinstance(p.bid, D) and p.ask - p.bid == D('.00012')
                                    for p in precios))

    def test_bt_t02_patron_relativo_sin_estado_ni_lectura_historial(self):
        class HistorialProhibido:
            def __iter__(self):
                raise AssertionError('No debe leer el historial')

        patron = ['SUBE'] * 5
        predictor = PredictorFijo(patron, D('.001'), D('.00012'))
        patron[0] = 'BAJA'
        for bid in map(D, ('1.25000', '1.25100', '1.24900', '1.25000')):
            precio = Price(bid, bid + D('.00012'))
            for historial in ([], [object()], HistorialProhibido()):
                resultado = predictor.predecir(historial, precio, 5)
                self.assertEqual([p.bid - bid for p in resultado],
                                 [k * D('.001') for k in range(1, 6)])
                self.assertEqual(precio.bid, bid)
            resultado.clear()
            self.assertEqual(len(predictor.predecir([], precio, 5)), 5)

    def test_bt_t03_configuracion_invalida(self):
        for patron in ([], 'SUBE', ['OTRO'], [True], [1]):
            with self.subTest(patron=patron), self.assertRaises((ValueError, TypeError)):
                PredictorFijo(patron, D('.001'), D('.00012'))
        for valor in (D(0), D('-1'), D('NaN'), D('Infinity'), True, '.001', .001):
            for parametro in ('R', 'spread'):
                with self.subTest(parametro=parametro, valor=valor):
                    with self.assertRaises((ValueError, TypeError)):
                        PredictorFijo(['SUBE'], valor if parametro == 'R' else D('.001'),
                                      valor if parametro == 'spread' else D('.00012'))
        predictor = PredictorFijo(['BAJA'], D('.001'), D('.00012'))
        for n in (0, 2, True, 1.0):
            with self.assertRaises((ValueError, TypeError)):
                predictor.predecir([], Price(D('1.25'), D('1.25012')), n)
        for precio in (Price(D(0), D('.00012')), Price(D('NaN'), D('1')),
                       Price(D('1'), D('1')), Price(D('1'), D('.9')),
                       Price(D('.0005'), D('.00062')),
                       Price(1.25, 1.25012)):
            with self.subTest(precio=precio), self.assertRaises((ValueError, TypeError)):
                predictor.predecir([], precio, 1)
