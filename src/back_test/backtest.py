from typing import List

from back_test.serie_velas_base import SerieVelasBase
from back_test.backtest_analysis import BacktestAnalyzer

from drawing.equity_drawing import EquityDrawing
from drawing.forex_drawing import ForexDrawing
from drawing.predictor_drawing import PredictorDrawing

from mcpa.controlador import ControladorMPC
from mcpa.estado import EstadoControlador


class BackTest:
    """
    Orquesta la simulación del MPC sobre una serie de velas.

    BackTest es responsable de:
    - Iterar sobre la serie de velas.
    - Pasar cada vela e historial al controlador.
    - Dibujar las gráficas de depuración.

    El Market es propiedad del ControladorMPC.
    BackTest no crea ni accede al Market directamente.
    """

    def __init__(
        self,
        serie: SerieVelasBase,
        controlador: ControladorMPC,
        n_historico: int = 10,
        debug: bool = False,
    ):
        self._serie = serie
        self._controlador = controlador
        self._n_historico = n_historico
        self._debug = debug

    # ------------------------------------------------------------------
    # Ejecución principal
    # ------------------------------------------------------------------

    def ejecutar(self) -> List[EstadoControlador]:
        """
        Ejecuta el backtest completo sobre la serie de velas.

        Con debug=False solo se dibuja el informe final de evolución.
        Con debug=True  se añaden 3 gráficas detalladas por cada instante.

        Returns
        -------
        Lista de EstadoControlador registrados por el controlador,
        uno por cada instante factible.
        """
        velas = self._serie.velas()
        n_horizonte = self._controlador._n_horizonte

         # Solo instantes con histórico suficiente y horizonte futuro completo
        i_inicio = self._n_historico
        i_fin_exclusivo = len(velas) - n_horizonte

        for i in range(i_inicio, i_fin_exclusivo):

            # i es el instante actual, que corresponde al cierre de la vela i-1 y al comienzo de la vela i

            print(f'BackTest: instante {i}/{len(velas)}')

            historial = velas[i - self._n_historico:i]  # Velas que cierran en el instante actual i (no incluye la vela i)

            vela_cierra = velas[i-1]        # En tiempo real se conocerá esta vela
            precio_actual = vela_cierra.close  

            vela_abre = velas[i]            # En tiempo real NO se concerá esta vela. Se lee para conocer el timstamp actual
            timestamp_actual = vela_abre.timestamp
            
            ###############################################################
            # Para depurar. El instante es i, que es el cierre de la vela i-1 y el comienzo de la vela i           
            open_bid = vela_abre.open.bid            # ESTAMOS AQUI, al comienzo de la vela i o al cierre de la vela i-1
                                                     # El histórico termina aquí. La prediccion comienza aqui   
            close_bid_menos1 = vela_cierra.close.bid # Coincide con el anterior
            
            open_historico = historial[0].open.bid    # Historico desde aquí ...
            close_historico = historial[-1].close.bid # ... hasta aquí. ESTE COINCIDE CON OPEN DE LA VELA ACTUAL
            ###############################################################

            resultado = self._controlador.ejecutar(
                instante=i,
                precio_actual=precio_actual,
                timestamp=timestamp_actual,
                historial=historial,
            )

            # Dibuja las gráficas de depuración solo si debug=True y hay resultado factible
            if self._debug and resultado is not None:
                problema, res, estado = resultado

                res.imprimir_operaciones(titulo=f"OPERACIONES k={i}")

                # # Gráfica 1: historial + predicción + reales
                # precios_reales_futuros = velas[i + 1: i + 1 + n_horizonte]
                # PredictorDrawing().draw(
                #     historial=historial,
                #     precio_actual=precio_actual,
                #     precios_acierto=estado.precios_acierto,
                #     precios_reales=precios_reales_futuros,
                #     instante=i,
                # )

                # Gráfica 2: Solver
                # ForexDrawing().draw(
                #     problema=problema,
                #     solucion=res,
                #     titulo=f'Instante k={i} — Solver y posiciones',
                # )

                # Gráfica 3: trayectoria vs EQ real del instante
                # eq_acierto = [res.eq(k, 'a') for k in range(1, n_horizonte + 1)]
                # eq_fallo   = [res.eq(k, 'f') for k in range(1, n_horizonte + 1)]

                # EquityDrawing().draw_trayectoria_instante(
                #     instante=estado.instante,
                #     eq_real=float(estado.eq_despues_operar),
                #     trayectoria_acierto=estado.trayectoria_acierto,
                #     trayectoria_fallo=estado.trayectoria_fallo,
                #     eq_acierto=eq_acierto,
                #     eq_fallo=eq_fallo,
                # )

        # Gráfica de evolución final + informe por consola
        estados = self._controlador.estados
        if estados:
            self.grafica_magnitudes(estados)
            self.imprimir_informe(estados)

            # Analiza los resultados del backtest y genera métricas y estadísticas
            market = self._controlador.market
            analysis = BacktestAnalyzer().analyze(
                estados=estados,
                positions_closed=market.positions_closed,
                positions_open=market.positions_open,
            )

            # Ejemplos de uso
            print("" for i in range(0, 50))
            print("ANALISIS DEL BACK TEST")

            print("Ratio WinLoss (>1):", analysis.metrics.win_rate)
            print("Max Drawdown:", analysis.metrics.max_drawdown)

            print("\n\nOperaciones:")
            for t in analysis.trades:
                print(t.ticket, t.tipo, t.pnl_realized, t.is_closed)

        return estados

    # ------------------------------------------------------------------
    # Graficos
    # ------------------------------------------------------------------
    def grafica_magnitudes(self,  estados: List[EstadoControlador]):
        EquityDrawing().draw_evolucion(estados)

    # ------------------------------------------------------------------
    # Informe
    # ------------------------------------------------------------------

    def imprimir_informe(
        self,
        estados: List[EstadoControlador],
        titulo: str = 'INFORME BACKTEST',
    ) -> None:
        """
        Imprime por consola el informe por instante y las estadísticas
        finales a partir de los EstadoControlador registrados.

        Parameters
        ----------
        estados : Lista de EstadoControlador devuelta por ejecutar().
        titulo  : Cabecera del informe.
        """
        print()
        print('=' * 74)
        print(f'  {titulo}')
        print('=' * 74)
        print(
            f'  {"Instante":>9} {"EQ antes":>10} {"EQ después":>11} '
            f'{"EQ acierto k1":>13} {"EQ fallo k1":>12} {"BN cerrar":>10}'
        )
        print(
            f'  {"-"*9} {"-"*10} {"-"*11} {"-"*13} {"-"*12} {"-"*10}'
        )
        for e in estados:
            eq_antes   = float(e.eq_antes_operar)   if e.eq_antes_operar   is not None else 0.0
            eq_despues = float(e.eq_despues_operar) if e.eq_despues_operar is not None else 0.0
            eq_a_k1    = float(e.eq_acierto_k1)     if e.eq_acierto_k1    is not None else 0.0
            eq_f_k1    = float(e.eq_fallo_k1)       if e.eq_fallo_k1      is not None else 0.0
            bn         = float(e.bn_al_cerrar)       if e.bn_al_cerrar     is not None else 0.0
            print(
                f'  {e.instante:>9} {eq_antes:>+10.2f} {eq_despues:>+11.2f} '
                f'{eq_a_k1:>+13.2f} {eq_f_k1:>+12.2f} {bn:>+10.2f}'
            )

        # ── Estadísticas agregadas ──────────────────────────────────
        bn_total     = sum(
            float(e.bn_al_cerrar) for e in estados if e.bn_al_cerrar is not None
        )
        bn_positivos = [
            float(e.bn_al_cerrar) for e in estados
            if e.bn_al_cerrar is not None and float(e.bn_al_cerrar) > 0
        ]
        bn_negativos = [
            float(e.bn_al_cerrar) for e in estados
            if e.bn_al_cerrar is not None and float(e.bn_al_cerrar) < 0
        ]
        n_total   = len(estados)
        n_ganados = len(bn_positivos)
        n_perdidos= len(bn_negativos)
        win_rate  = n_ganados / n_total if n_total > 0 else 0.0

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
