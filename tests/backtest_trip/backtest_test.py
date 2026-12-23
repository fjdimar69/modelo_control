from decimal import Decimal
from typing import List
import unittest

from back_test.backtest import BackTest
from back_test.serie_velas_simple import SerieVelasSimple
from lp_model.differences_solver_estrategias import EstrategiaMaximinFallo
from lp_model.differences_solver_estrategias import EstrategiaMaximizarAcierto
from lp_model.differences_solver_estrategias import SolverEstrategia
from common import Candle
from market.price import Price
from mcpa.controlador import ControladorMPC
from mcpa.estado import EstadoControlador
from predict_ia.predictor_base import PredictorBase
from mcpa.trayectoria_acierto import TrayectoriaAcierto
from mcpa.trayectoria_base import CalculadorTrayectoriaBase
from mcpa.trayectoria_fallo import TrayectoriaFallo


# ------------------------------------------------------------------
# Helpers de trayectoria — funciones de módulo, no miembros del test
# ------------------------------------------------------------------

def _trayectoria_acierto(escalon: float) -> TrayectoriaAcierto:
    return TrayectoriaAcierto(
        escalon_base=escalon,
        escalon_min=0.1,
        escalon_max=2.0,
        factor_subida=1.2,
        factor_bajada=0.8,
    )


def _trayectoria_fallo() -> TrayectoriaFallo:
    return TrayectoriaFallo.desde_lots_max(
        lots_max=0.1,
        step_pips=100.0,
        spread_pips=12.0,
    )


class PredictorControlado(PredictorBase):
    """
    Predictor de prueba que devuelve predicciones predefinidas,
    una por cada llamada a predecir().

    En la i-ésima llamada se devuelve predicciones[i].
    Si se agota la lista, repite la última predicción.
    """

    def __init__(self, predicciones: List[List[Price]]):
        self._predicciones = predicciones
        self._llamada = 0

    def predecir(
        self,
        historial: List[Candle],
        precio_actual: Price,
        n_horizonte: int,
    ) -> List[Price]:
        idx = min(self._llamada, len(self._predicciones) - 1)
        self._llamada += 1
        return self._predicciones[idx]


class BackTestTests(unittest.TestCase):
    """
    Pruebas unitarias del BackTest con predicciones controladas.

    Convención de predicciones
    --------------------------
    Usar _predicciones_desde_bids para construir la cadena de predicciones.
    Cada fila es una iteración y debe tener exactamente N_HORIZONTE bids,
    uno por cada instante futuro k=1..N_HORIZONTE.

    Ejemplo — 3 iteraciones, horizonte N=5:
        predicciones = self._predicciones_desde_bids([
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],   # iteración 0: sube
            ['1.24900', '1.24800', '1.24700', '1.24600', '1.24500'],   # iteración 1: baja
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],   # iteración 2: sube
        ])
    """

    SPREAD      = Decimal('0.00012')
    STEP        = Decimal('0.00100')
    N_HORIZONTE = 5
    N_HISTORICO = 10

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _precio(self, bid: Decimal) -> Price:
        return Price(bid=bid, ask=bid + self.SPREAD)

    def _predicciones_desde_bids(
        self,
        bids_por_iteracion: List[List[str]],
    ) -> List[List[Price]]:
        """
        Convierte una lista de listas de bids (str) en la cadena de
        predicciones que acepta PredictorControlado.

        Cada fila debe tener exactamente N_HORIZONTE bids (uno por k=1..N").
        Lanza ValueError si alguna fila no cumple esta condición.

        Parameters
        ----------
        bids_por_iteracion : Lista de filas, una por iteración.
                             Cada fila debe tener exactamente N_HORIZONTE bids.

        Returns
        -------
        List[List[Price]] listo para pasar a PredictorControlado.
        """
        for i, fila in enumerate(bids_por_iteracion):
            if len(fila) != self.N_HORIZONTE:
                raise ValueError(
                    f"Iteración {i}: se esperaban {self.N_HORIZONTE} bids "
                    f"pero se recibieron {len(fila)}."
                )
        return [
            [self._precio(Decimal(bid)) for bid in fila]
            for fila in bids_por_iteracion
        ]

    def _build_backtest(
        self,
        secuencia: List[int],
        predicciones: List[List[Price]],
        trayectoria: CalculadorTrayectoriaBase,
        estrategia: SolverEstrategia = None,
        debug: bool = True,
    ) -> BackTest:
        if estrategia is None:
            estrategia = EstrategiaMaximinFallo()

        serie = SerieVelasSimple(
            p0=Decimal('1.25000'),
            secuencia=secuencia,
            spread=self.SPREAD,
            step=self.STEP,
        )
        predictor = PredictorControlado(predicciones)
        controlador = ControladorMPC(
            predictor=predictor,
            calculador_trayectoria=trayectoria,
            n_horizonte=self.N_HORIZONTE,
            spread=self.SPREAD,
            estrategia=estrategia,
        )
        return BackTest(
            serie=serie,
            controlador=controlador,
            n_historico=self.N_HISTORICO,
            debug=debug,
        )

    def _imprimir_informe(
        self,
        registros: List[EstadoControlador],
        titulo: str = 'INFORME BACKTEST',
    ) -> None:
        """
        Imprime por consola el informe por instante y las estadísticas finales
        a partir de los EstadoControlador registrados.

        Parameters
        ----------
        registros : Lista de EstadoControlador devuelta por backtest.ejecutar().
        titulo    : Cabecera del informe.
        """
        print()
        print('=' * 74)
        print(f'  {titulo}')
        print('=' * 74)
        print(
            f'  {"Instante":>9} {"EQ antes":>10} {"EQ después":>11} '
            f'{"EQ aciert k1":>13} {"EQ fallo k1":>12} {"BN cerrar":>10}'
        )
        print(
            f'  {"-"*9} {"-"*10} {"-"*11} {"-"*13} {"-"*12} {"-"*10}'
        )
        for e in registros:
            eq_antes   = float(e.eq_antes_operar)   if e.eq_antes_operar   is not None else 0.0
            eq_despues = float(e.eq_despues_operar) if e.eq_despues_operar is not None else 0.0
            eq_a_k1    = float(e.eq_acierto_k1)     if e.eq_acierto_k1    is not None else 0.0
            eq_f_k1    = float(e.eq_fallo_k1)       if e.eq_fallo_k1      is not None else 0.0
            bn         = float(e.bn_al_cerrar)       if e.bn_al_cerrar     is not None else 0.0
            print(
                f'  {e.instante:>9} {eq_antes:>+10.2f} {eq_despues:>+11.2f} '
                f'{eq_a_k1:>+13.2f} {eq_f_k1:>+12.2f} {bn:>+10.2f}'
            )

        # ── Estadísticas agregadas desde los propios registros ──────
        bn_total   = sum(float(e.bn_al_cerrar) for e in registros if e.bn_al_cerrar is not None)
        bn_positivos = [float(e.bn_al_cerrar) for e in registros
                        if e.bn_al_cerrar is not None and float(e.bn_al_cerrar) > 0]
        bn_negativos = [float(e.bn_al_cerrar) for e in registros
                        if e.bn_al_cerrar is not None and float(e.bn_al_cerrar) < 0]
        n_total    = len(registros)
        n_ganados  = len(bn_positivos)
        n_perdidos = len(bn_negativos)
        win_rate   = n_ganados / n_total if n_total > 0 else 0.0

        print()
        print('=' * 74)
        print('  ESTADÍSTICAS FINALES')
        print('=' * 74)
        print(f'  Instantes ejecutados : {n_total}')
        print(f'  Instantes con BN > 0 : {n_ganados}')
        print(f'  Instantes con BN < 0 : {n_perdidos}')
        print(f'  Win rate             : {win_rate:.2%}')
        print(f'  BN total acumulado   : {bn_total:+.2f} pips·lotes')
        if bn_positivos:
            print(f'  BN medio ganador     : {sum(bn_positivos)/len(bn_positivos):+.2f}')
        if bn_negativos:
            print(f'  BN medio perdedor    : {sum(bn_negativos)/len(bn_negativos):+.2f}')
        print('=' * 74)
        print()

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------

    def kk_test_tres_instantes_acierto_acierto(self):
        """
        Ejecuta tres iteraciones con predicciones alcista/bajista/alcista.
        Horizonte de optimización: N=5 velas.

        Serie: 12 movimientos → 13 velas.
        Con n_historico=10 se obtienen exactamente 3 iteraciones (i=10,11,12).

        Con debug=True se genera por cada iteración:
          - Gráfica 1: historial + predicción acierto + precios reales.
          - Gráfica 2: árbol LP de precios y posiciones.
          - Gráfica 3: trayectoria vs equity real.
        """
        secuencia = [1, 0] * 6  # 12 movimientos, zigzag

        predicciones = self._predicciones_desde_bids([
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],   # iteración 0 (i=10): alcista
            ['1.25000', '1.24900', '1.24800', '1.24900', '1.24800'],   # iteración 1 (i=11): bajista
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],   # iteración 2 (i=12): alcista
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_acierto(0.5),
        )

        registros = backtest.ejecutar()

        self.assertEqual(len(registros), 3)
        self.assertEqual([r.instante for r in registros], [10, 11, 12])
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsInstance(registro.eq_despues_operar, float)

    def kktest_tres_instantes_fallo_fallo(self):
        """
        Ejecuta tres iteraciones con predicciones alcista/bajista/alcista.
        Horizonte de optimización: N=5 velas.

        Serie: 12 movimientos → 13 velas.
        Con n_historico=10 se obtienen exactamente 3 iteraciones (i=10,11,12).

        Con debug=True se genera por cada iteración:
          - Gráfica 1: historial + predicción acierto + precios reales.
          - Gráfica 2: árbol LP de precios y posiciones.
          - Gráfica 3: trayectoria vs equity real.
        """
        secuencia = [1, 0] * 6  # 12 movimientos, zigzag

        predicciones = self._predicciones_desde_bids([
            ['1.24900', '1.25000', '1.24900', '1.25000', '1.25100'],   # iteración 0 (i=10):
            ['1.25200', '1.25100', '1.25000', '1.25100', '1.25200'],   # iteración 1 (i=11):
            ['1.24900', '1.25000', '1.25100', '1.25200', '1.25100'],   # iteración 2 (i=12):
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_acierto(0.5),
        )

        registros = backtest.ejecutar()

        self.assertEqual(len(registros), 3)
        self.assertEqual([r.instante for r in registros], [10, 11, 12])
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsInstance(registro.eq_despues_operar, float)

    def kktest_tres_instantes_acierto_fallo(self):
        """
        Ejecuta tres iteraciones con predicciones alcista/bajista/alcista.
        Horizonte de optimización: N=5 velas.

        Serie: 12 movimientos → 13 velas.
        Con n_historico=10 se obtienen exactamente 3 iteraciones (i=10,11,12).

        Con debug=True se genera por cada iteración:
          - Gráfica 1: historial + predicción acierto + precios reales.
          - Gráfica 2: árbol LP de precios y posiciones.
          - Gráfica 3: trayectoria vs equity real.
        """
        secuencia = [1, 0] * 6  # 12 movimientos, zigzag

        predicciones = self._predicciones_desde_bids([
            ['1.25100', '1.25000', '1.24900', '1.25000', '1.25100'],   # iteración 0 (i=10):
            ['1.25200', '1.25100', '1.25000', '1.25100', '1.25200'],   # iteración 1 (i=11):
            ['1.25100', '1.25000', '1.25100', '1.25200', '1.25100'],   # iteración 2 (i=12):
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_acierto(0.5),
        )

        registros = backtest.ejecutar()

        self.assertEqual(len(registros), 3)
        self.assertEqual([r.instante for r in registros], [10, 11, 12])
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsInstance(registro.eq_despues_operar, float)

    def kktest_tres_instantes_fallo_acierto(self):
        """
        Ejecuta tres iteraciones con predicciones alcista/bajista/alcista.
        Horizonte de optimización: N=5 velas.

        Serie: 12 movimientos → 13 velas.
        Con n_historico=10 se obtienen exactamente 3 iteraciones (i=10,11,12).

        Con debug=True se genera por cada iteración:
          - Gráfica 1: historial + predicción acierto + precios reales.
          - Gráfica 2: árbol LP de precios y posiciones.
          - Gráfica 3: trayectoria vs equity real.
        """
        secuencia = [1, 0] * 6  # 12 movimientos, zigzag

        predicciones = self._predicciones_desde_bids([
            ['1.25100', '1.25000', '1.24900', '1.25000', '1.25100'],   # iteración 0 (i=10):
            ['1.25000', '1.25100', '1.25000', '1.25100', '1.25200'],   # iteración 1 (i=11):
            ['1.25100', '1.25000', '1.25100', '1.25200', '1.25100'],   # iteración 2 (i=12):
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_fallo(),
            estrategia=EstrategiaMaximizarAcierto(),
        )

        registros = backtest.ejecutar()

        self.assertEqual(len(registros), 3)
        self.assertEqual([r.instante for r in registros], [10, 11, 12])
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsInstance(registro.eq_despues_operar, float)

    def test_tres_instantes_fallo_acierto_maximizar_acierto(self):
        """
        Igual que test_tres_instantes_fallo_acierto pero usando
        EstrategiaMaximizarAcierto con TrayectoriaFallo para comparar resultados.

        TrayectoriaFallo se construye desde los parámetros de mercado reales
        mediante desde_lots_max(), garantizando factibilidad del LP.

        Horizonte de optimización: N=5 velas.

        Serie: 12 movimientos → 13 velas.
        Con n_historico=10 se obtienen exactamente 3 iteraciones (i=10,11,12).

        Con debug=True se genera por cada iteración:
          - Gráfica 1: historial + predicción acierto + precios reales.
          - Gráfica 2: árbol LP de precios y posiciones.
          - Gráfica 3: trayectoria vs equity real.
        """
        secuencia = [1, 0] * 6  # 12 movimientos, zigzag

        predicciones = self._predicciones_desde_bids([
            ['1.25100', '1.25000', '1.24900', '1.25000', '1.25100'],   # iteración 0 (i=10):
            ['1.25000', '1.25100', '1.25000', '1.25100', '1.25200'],   # iteración 1 (i=11):
            ['1.25100', '1.25000', '1.25100', '1.25200', '1.25100'],   # iteración 2 (i=12):
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_fallo(),
            estrategia=EstrategiaMaximizarAcierto(),
        )

        registros = backtest.ejecutar()

        self.assertEqual(len(registros), 3)
        self.assertEqual([r.instante for r in registros], [10, 11, 12])
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsInstance(registro.eq_despues_operar, float)

    def kktest_trayectoria_fallo_fallo_fallo(self):
        """
        Prueba de la clase TrayectoriaFallo con distintos valores de eq_real.
        """

        # Crea la trayectoria
        trayectoria_class = _trayectoria_fallo()

        trayectoria = trayectoria_class.calcular(eq_real=0.0, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=-11.4, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=-20.36, instante=0, n_horizonte=5)

        a = 0

    def kktest_trayectoria_fallo_acierto_fallo(self):
        """
        Prueba de la clase TrayectoriaFallo con distintos valores de eq_real.
        """

        # Crea la trayectoria
        trayectoria_class = _trayectoria_fallo()

        trayectoria = trayectoria_class.calcular(eq_real=0.0, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=5.0, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=0.0, instante=0, n_horizonte=5)

        a = 0

    def kktest_trayectoria_fallo_acierto_acierto(self):
        """
        Prueba de la clase TrayectoriaFallo con distintos valores de eq_real.
        """

        # Crea la trayectoria
        trayectoria_class = _trayectoria_fallo()

        trayectoria = trayectoria_class.calcular(eq_real=0.0, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=5.0, instante=0, n_horizonte=5)

        trayectoria = trayectoria_class.calcular(eq_real=10.0, instante=0, n_horizonte=5)

        a = 0

    def test_diez_instantes_acierto_fallo_alternado_maximizar_acierto(self):
        """
        Ejecuta 10 instantes con EstrategiaMaximizarAcierto + TrayectoriaFallo.

        Patrón de predicciones (acierto/fallo alternado):
          · Instantes pares  (i=10,12,14,16,18): predictor predice subida → ACIERTO.
          · Instantes impares (i=11,13,15,17,19): predictor predice subida
            pero la serie baja → FALLO.

        Serie: [1,0]*12 = 24 movimientos → 25 velas.
          Con n_historico=10 se obtienen exactamente 15 iteraciones posibles,
          pero solo se usan las primeras 10 (i=10..19).

        debug=False → sin gráficas intermedias.
        El informe final lo imprime backtest.ejecutar() automáticamente.
        """
        secuencia = [1, 0] * 12   # 24 movimientos → 25 velas

        predicciones = self._predicciones_desde_bids([
            # i=10 (precio real sube → ACIERTO): predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=11 (precio real baja → FALLO):   predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=12 (precio real sube → ACIERTO): predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=13 (precio real baja → FALLO):   predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=14 (precio real sube → ACIERTO): predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=15 (precio real baja → FALLO):   predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=16 (precio real sube → ACIERTO): predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=17 (precio real baja → FALLO):   predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=18 (precio real sube → ACIERTO): predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
            # i=19 (precio real baja → FALLO):   predice subida
            ['1.25100', '1.25200', '1.25300', '1.25400', '1.25500'],
        ])

        backtest = self._build_backtest(
            secuencia=secuencia,
            predicciones=predicciones,
            trayectoria=_trayectoria_fallo(),
            estrategia=EstrategiaMaximizarAcierto(),
            debug=False,
        )

        # ejecutar() ya llama a draw_evolucion() e imprimir_informe() internamente
        registros = backtest.ejecutar()

        # ── Aserciones ────────────────────────────────────────────────
        self.assertEqual(len(registros), 10)
        self.assertEqual([r.instante for r in registros], list(range(10, 20)))
        for registro in registros:
            self.assertIsNotNone(registro.eq_despues_operar)
            self.assertIsNotNone(registro.eq_acierto_k1)
            self.assertIsNotNone(registro.eq_fallo_k1)


if __name__ == '__main__':
    unittest.main()
