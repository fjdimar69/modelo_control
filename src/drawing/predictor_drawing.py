import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from typing import List, Optional

from market.candle import Candle
from market.price import Price


class PredictorDrawing:
    """
    Gráfica 1 del backtest: historial + predicción acierto + precios reales.

    Muestra en el eje horizontal:
    - Precios open.bid del historial (índices negativos desde -n_historico a -1).
    - Precio actual k=0.
    - Precios predichos acierto k=1..N.
    - Precios reales k=1..N (truco del backtest, no disponible en producción).

    Los precios de fallo no se muestran: son internos al modelo LP.
    """

    _COLOR_HISTORIAL = '#607D8B'   # gris
    _COLOR_ACTUAL    = '#212121'   # negro
    _COLOR_ACIERTO   = '#2196F3'   # azul
    _COLOR_REAL      = '#43A047'   # verde

    def draw(
        self,
        historial: List[Candle],
        precio_actual: Price,
        precios_acierto: List[Price],
        precios_reales: Optional[List[Candle]],
        instante: int,
        mostrar: bool = True,
        guardar_en: Optional[str] = None,
    ) -> plt.Figure:
        """
        Parameters
        ----------
        historial       : Velas del historial (entrada del predictor).
        precio_actual   : Price en k=0.
        precios_acierto : Precios predichos en escenario de acierto k=1..N.
        precios_reales  : Velas reales k=1..N (solo en backtest).
        instante        : Índice temporal actual (para el título).
        """
        n_hist = len(historial)
        n_pred = len(precios_acierto)

        idx_hist   = list(range(-n_hist, 0))
        idx_actual = [0]
        idx_pred   = list(range(1, n_pred + 1))

        bids_hist    = [float(c.open.bid) for c in historial]
        bid_actual   = float(precio_actual.bid)
        bids_acierto = [float(p.bid) for p in precios_acierto]

        fig, ax = plt.subplots(figsize=(14, 5))
        fig.suptitle(
            f'Instante k={instante} — Historial + Predicción + Reales',
            fontsize=13, fontweight='bold',
        )

        # Historial
        ax.plot(idx_hist, bids_hist,
                color=self._COLOR_HISTORIAL, linewidth=1.5,
                marker='o', markersize=4, label='Historial')

        # Unión historial → actual
        ax.plot([idx_hist[-1], 0], [bids_hist[-1], bid_actual],
                color=self._COLOR_HISTORIAL, linewidth=1.5, linestyle='--')

        # Precio actual k=0
        ax.scatter([0], [bid_actual],
                   color=self._COLOR_ACTUAL, s=80, zorder=5, label='k=0 actual')

        # Predicción acierto
        ax.plot([0] + idx_pred, [bid_actual] + bids_acierto,
                color=self._COLOR_ACIERTO, linewidth=1.5,
                marker='o', markersize=4, label='Predicción acierto')

        # Precios reales (truco backtest)
        if precios_reales:
            bids_reales = [float(c.open.bid) for c in precios_reales]
            idx_reales  = list(range(1, len(bids_reales) + 1))
            ax.plot([0] + idx_reales, [bid_actual] + bids_reales,
                    color=self._COLOR_REAL, linewidth=2,
                    marker='s', markersize=5, label='Reales (backtest)')

        # Línea vertical en k=0
        ax.axvline(x=0, color='#BDBDBD', linewidth=1, linestyle=':')

        ax.set_xlabel('Instante relativo a k=0')
        ax.set_ylabel('Precio bid')
        ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.5f'))
        ax.set_xticks(idx_hist + idx_actual + idx_pred)
        ax.grid(True, linestyle='--', alpha=0.3)
        ax.legend(fontsize=9)
        plt.tight_layout()

        if guardar_en:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show(block=True)

        return fig
