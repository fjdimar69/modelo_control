import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
from typing import Optional

from back_test.serie_velas_base import SerieVelasBase


class SerieDrawing:
    """
    Dibuja la serie de velas de un SerieVelasBase.

    Muestra una línea temporal con el precio open.bid de cada vela,
    anotando los extremos y puntos de inflexión.
    """

    def draw(
        self,
        serie: SerieVelasBase,
        titulo: str = 'Serie de velas',
        mostrar: bool = True,
        guardar_en: Optional[str] = None,
    ) -> plt.Figure:
        velas = serie.velas()
        precios = [float(v.open.bid) for v in velas]
        indices = list(range(len(precios)))

        fig, ax = plt.subplots(figsize=(max(12, len(precios) // 5), 5))
        fig.suptitle(titulo, fontsize=14, fontweight='bold')

        ax.plot(indices, precios, color='#2196F3', linewidth=1.5, zorder=2)
        ax.scatter(indices, precios, color='#2196F3', s=20, zorder=3)

        # Anotar inflexiones, inicio y fin
        media = sum(precios) / len(precios)
        for i in range(len(precios)):
            anotar = (
                i == 0
                or i == len(precios) - 1
                or (i > 0 and i < len(precios) - 1
                    and ((precios[i] > precios[i - 1] and precios[i] > precios[i + 1])
                         or (precios[i] < precios[i - 1] and precios[i] < precios[i + 1]))))
            if anotar:
                offset = 6 if precios[i] >= media else -12
                ax.annotate(
                    f'{precios[i]:.5f}',
                    xy=(i, precios[i]),
                    xytext=(0, offset),
                    textcoords='offset points',
                    fontsize=7,
                    ha='center',
                    color='#37474F',
                )

        ax.set_xlabel('Instante')
        ax.set_ylabel('Precio open bid')
        ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.5f'))
        ax.set_xticks(np.arange(0, len(precios), 10))
        ax.grid(True, linestyle='--', alpha=0.4)
        ax.set_xlim(-0.5, len(precios) - 0.5)
        plt.tight_layout()

        if guardar_en:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show(block=True)

        return fig