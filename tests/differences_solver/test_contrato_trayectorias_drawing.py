"""Transporte de None y metadatos; ninguna modificación de la formulación."""

import unittest

from test_equivalencia_modelos import MODELOS, configurar, posiciones
from lp_model.differences_solver_estrategias import EstrategiaCustom
from lp_model.differences_solver_estrategias import EstrategiaMaximizarAcierto
from lp_model.differences_solver_estrategias import (
    EstrategiaMaximizarEquityConTrayectoriaFallo, ObjetivoEquity,
)


class TestContratoTrayectoriasDrawing(unittest.TestCase):
    def test_none_independiente_se_conserva_en_ambos_modelos(self):
        for clase in MODELOS:
            for ta, tf in ((None, None), (None, [0.]), ([0.], None), ([0.], [0.])):
                for estrategia in (EstrategiaMaximizarAcierto(), EstrategiaCustom()):
                    with self.subTest(modelo=clase.__name__, ta=ta, tf=tf,
                                      estrategia=type(estrategia).__name__):
                        modelo = configurar(clase, estrategia)
                        p, s = modelo.solve(ta, tf)
                        self.assertEqual(p.trayectoria_acierto, None if ta is None else tuple(ta))
                        self.assertEqual(p.trayectoria_fallo, None if tf is None else tuple(tf))
                        self.assertEqual(p.uso_trayectorias, {'a': 'ignorada', 'f': 'ignorada'})
                        for mag in s.magnitudes.values():
                            self.assertIsNotNone(mag.eq_sin_redondear)
                            self.assertEqual(mag.eq, round(mag.eq_sin_redondear, 2))

    def test_suelo_fallo_acierto_ausente_y_posiciones_previas(self):
        for clase in MODELOS:
            for previas in ([], posiciones()):
                modelo = configurar(clase, EstrategiaMaximizarEquityConTrayectoriaFallo(
                    ObjetivoEquity.FINAL), previas=previas)
                p, s = modelo.solve(None, [-20.])
                self.assertIsNone(p.trayectoria_acierto)
                self.assertEqual(p.trayectoria_fallo, (-20.,))
                self.assertEqual(p.uso_trayectorias, {'a': 'ignorada', 'f': 'suelo'})
                self.assertGreaterEqual(s.magnitudes[1, 'f'].eq_sin_redondear, -20. - 1e-6)
                with self.assertRaisesRegex(ValueError, 'trayectoria_fallo'):
                    modelo.solve(None, None)

    def test_ningun_cambio_en_ecuaciones_objetivo_ni_optimo_por_none_ignorado(self):
        for clase in MODELOS:
            for crear in (EstrategiaMaximizarAcierto, EstrategiaCustom,
                          lambda: EstrategiaMaximizarEquityConTrayectoriaFallo(ObjetivoEquity.FINAL)):
                modelos = [configurar(clase, crear()) for _ in range(2)]
                problemas, resultados = [], []
                for modelo, ta in zip(modelos, (None, [999.])):
                    ctx = modelo._build_model(0, False)
                    modelo._estrategia.aplicar(ctx.lp, ctx.EQ, ctx.N, ta, [-20.], False)
                    problemas.append(ctx.lp.ExportModelAsLpFormat(False))
                    # La llamada pública resuelve un contexto fresco.
                    resultados.append(modelo.solve(ta, [-20.])[1])
                self.assertEqual(problemas[0], problemas[1])
                self.assertEqual(resultados[0], resultados[1])


if __name__ == '__main__':
    unittest.main()
