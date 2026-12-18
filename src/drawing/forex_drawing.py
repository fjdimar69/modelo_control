import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
from decimal import Decimal
from typing import List, Optional

from lp_model.resultado import ProblemaSolver, ResultadoSolver, PosicionResultado


class ForexDrawing:
    """
    Dibuja el problema y la solución de DifferencesSolver en dos paneles:

    Panel superior — Árbol de precios a escala real con barras de trayectoria:
        · Eje Y izquierdo  = precio bid real.
        · Eje Y derecho    = pips·lote (barras de trayectoria).
        · Línea sólida entre nodos de acierto.
        · Línea punteada hacia los nodos de fallo.
        · Precio en una línea encima del nodo; BN/PL/EQ en una línea debajo.
        · Barras de trayectoria pegadas al eje X, escala propia.

    Panel inferior — Posiciones:
        · Línea horizontal por posición, desde apertura al último cierre.
        · Marca vertical sólida (acierto) o punteada (fallo) en cada cierre.
    """

    # ── Colores ───────────────────────────────────────────────────────
    _COLOR_ACIERTO    = '#2196F3'
    _COLOR_FALLO      = '#F44336'
    _COLOR_K0         = '#607D8B'
    _COLOR_COMPRA     = '#43A047'
    _COLOR_VENTA      = '#FB8C00'
    # Color de fondo de las barras: gris neutro donde destacan verde y rojo
    _COLOR_TRAYECTORIA      = '#B0BEC5'   # gris azulado neutro
    _COLOR_TRAYECTORIA_OK   = '#43A047'   # verde — EQ >= Tra
    _COLOR_TRAYECTORIA_FAIL = '#F44336'   # rojo  — EQ <  Tra

    # Colores líneas EQ
    _COLOR_EQ_ACIERTO = '#1565C0'   # azul oscuro
    _COLOR_EQ_FALLO   = '#B71C1C'   # rojo oscuro

    # ── Estética ──────────────────────────────────────────────────────
    _NODE_SIZE     = 120
    _FONT_POSICION = 14

    # Tamaños base de letra (N <= 3)
    _FONT_PRECIO_BASE   = 13
    _FONT_MAGNITUD_BASE = 30

    # Fracción del panel de precios que ocupan las barras (desde abajo)
    # 0.08 = las barras ocupan el 8% inferior del panel → muy bajas, sin solaparse
    _BARRA_FRACCION = 0.08

    # ── Tamaño dinámico de letra ──────────────────────────────────────

    @staticmethod
    def _font_size(base: int, n: int, min_size: int = 6) -> int:
        if n <= 3:
            return base
        return max(int(base * 3 / n), min_size)

    # ──────────────────────────────────────────────────────────────────
    # API pública
    # ──────────────────────────────────────────────────────────────────

    def draw(
        self,
        problema: ProblemaSolver,
        solucion: ResultadoSolver,
        titulo: str = 'Forex — Problema y Solución',
        mostrar: bool = True,
        guardar_en: Optional[str] = None,
    ) -> plt.Figure:
        fig, (ax_precios, ax_posiciones) = plt.subplots(
            nrows=2,
            figsize=(max(12, problema.n * 4), 12),
            gridspec_kw={'height_ratios': [3, 2]},
        )
        fig.suptitle(titulo, fontsize=16, fontweight='bold')

        self._dibujar_precios(ax_precios, problema, solucion)
        self._dibujar_posiciones(ax_posiciones, problema, solucion)

        plt.tight_layout()

        if guardar_en:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show(block=True)

        return fig

    # ──────────────────────────────────────────────────────────────────
    # Helpers: coordenadas
    # ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _bid(problema: ProblemaSolver, k: int, s) -> float:
        if k == 0:
            return float(problema.precio_inicial.bid)
        return float(problema.precio_acierto(k).bid) if s == 'a' \
               else float(problema.precio_fallo(k).bid)

    def _coordenadas(self, problema: ProblemaSolver):
        N = problema.n
        coords = {(0, None): (0.0, self._bid(problema, 0, None))}
        for k in range(1, N + 1):
            for s in ('a', 'f'):
                coords[(k, s)] = (float(k), self._bid(problema, k, s))
        return coords

    # ──────────────────────────────────────────────────────────────────
    # Panel superior: árbol de precios + barras de trayectoria
    # ──────────────────────────────────────────────────────────────────

    def _dibujar_precios(
        self,
        ax: plt.Axes,
        problema: ProblemaSolver,
        solucion: ResultadoSolver,
    ) -> None:
        N   = problema.n
        coo = self._coordenadas(problema)

        font_precio   = self._font_size(self._FONT_PRECIO_BASE,   N)
        font_magnitud = self._font_size(self._FONT_MAGNITUD_BASE, N)

        todos_y    = [y for _, y in coo.values()]
        y_min      = min(todos_y)
        y_max      = max(todos_y)
        rango_y    = (y_max - y_min) if y_max != y_min else 1e-4
        margen_y   = rango_y * 0.55
        offset_txt = rango_y * 0.08

        # -- Líneas del árbol --
        x0, y0 = coo[(0, None)]
        ax.plot([x0, coo[(1, 'a')][0]], [y0, coo[(1, 'a')][1]],
                color=self._COLOR_ACIERTO, linewidth=2, solid_capstyle='round')

        for k in range(1, N):
            xk, yk   = coo[(k, 'a')]
            xk1, yk1 = coo[(k + 1, 'a')]
            ax.plot([xk, xk1], [yk, yk1],
                    color=self._COLOR_ACIERTO, linewidth=2, solid_capstyle='round')

        for k in range(1, N + 1):
            xo, yo = coo[(0, None)] if k == 1 else coo[(k - 1, 'a')]
            xf, yf = coo[(k, 'f')]
            ax.plot([xo, xf], [yo, yf],
                    color=self._COLOR_FALLO, linewidth=1.5,
                    linestyle='--', dash_capstyle='round')

        # -- Nodos y etiquetas --
        def _nodo(k, s):
            xn, yn = coo[(k, s)]
            color = (self._COLOR_ACIERTO if s == 'a' else
                     self._COLOR_FALLO   if s == 'f' else
                     self._COLOR_K0)

            ax.scatter([xn], [yn], s=self._NODE_SIZE, color=color,
                       zorder=5, edgecolors='white', linewidths=1.0)

            # Precio en una sola línea
            etiqueta = f'{yn:.5f}' if k == 0 else f'P{k}{s}  {yn:.5f}'
            ax.text(xn, yn + offset_txt, etiqueta,
                    ha='center', va='bottom',
                    fontsize=font_precio, color=color, fontweight='bold')

            # Magnitudes en una sola línea
            if k == 0:
                texto = f'BN={solucion.bn0:+.2f}  PL={solucion.pl0:+.2f}  EQ={solucion.eq0:+.2f}'
                ax.text(xn, yn - offset_txt, texto,
                        ha='center', va='top',
                        fontsize=font_magnitud, color=self._COLOR_K0)
            else:
                mag   = solucion.magnitudes[(k, s)]
                texto = f'BN={mag.bn:+.2f}  PL={mag.pl:+.2f}  EQ={mag.eq:+.2f}'
                ax.text(xn, yn - offset_txt, texto,
                        ha='center', va='top',
                        fontsize=font_magnitud, color=color)

        _nodo(0, None)
        for k in range(1, N + 1):
            _nodo(k, 'a')
            _nodo(k, 'f')

        ax.set_xlim(-0.5, N + 0.5)
        ax.set_ylim(y_min - margen_y, y_max + margen_y)
        ax.set_xticks(range(N + 1))
        ax.set_xticklabels([f'k={k}' for k in range(N + 1)], fontsize=10)
        ax.yaxis.set_major_formatter(plt.FormatStrFormatter('%.5f'))
        ax.tick_params(axis='y', labelsize=9)
        ax.set_title('Árbol de precios, magnitudes y trayectoria', fontsize=14)
        ax.spines[['right', 'top']].set_visible(False)
        ax.grid(axis='y', linestyle=':', linewidth=0.5, alpha=0.4)

        leyenda = [
            Line2D([0], [0], color=self._COLOR_ACIERTO,     lw=2,   label='Acierto (precio)'),
            Line2D([0], [0], color=self._COLOR_FALLO,       lw=1.5, linestyle='--', label='Fallo (precio)'),
            mpatches.Patch(color=self._COLOR_TRAYECTORIA,   label='Trayectoria'),
            Line2D([0], [0], color=self._COLOR_EQ_ACIERTO,  lw=1.5, marker='D', markersize=4, label='EQ acierto'),
            Line2D([0], [0], color=self._COLOR_EQ_FALLO,    lw=1.5, marker='D', markersize=4, label='EQ fallo'),
        ]
        ax.legend(handles=leyenda, loc='upper left', fontsize=9)

    def _dibujar_trayectoria(
        self,
        ax: plt.Axes,
        problema: ProblemaSolver,
        solucion: ResultadoSolver,
        N: int,
    ) -> None:
        """
        Dibuja en el eje secundario (pips·lote):
            · Barras grises    → trayectoria exigida.
            · Línea azul oscuro → EQ acierto (debe estar sobre las barras).
            · Línea rojo oscuro → EQ fallo   (puede estar bajo las barras).

        Texto en cada barra: 'EQ +x.x >= +y.y Tra'
            Verde → restricción cumplida  (EQ acierto >= trayectoria)
            Rojo  → restricción violada   (EQ acierto <  trayectoria)
        """
        trayectoria = list(problema.trayectoria)
        if not trayectoria:
            return

        ks          = list(range(1, N + 1))
        eq_aciertos = [solucion.eq(k, 'a') for k in ks]
        eq_fallos   = [solucion.eq(k, 'f') for k in ks]

        # Escala: el máximo de los tres conjuntos de valores + EQ0
        todos_valores = trayectoria + eq_aciertos + eq_fallos + [solucion.eq0]
        max_val = max(abs(v) for v in todos_valores) if todos_valores else 1.0
        if max_val == 0:
            max_val = 1.0

        ax2 = ax.twinx()

        # ylim: positivo hasta max_val/_BARRA_FRACCION, negativo suficiente
        # para que EQ fallo negativo sea visible
        min_eq_fallo = min(eq_fallos)
        y_top    =  max_val / self._BARRA_FRACCION
        y_bottom = min(0.0, min_eq_fallo * 1.3)   # margen 30% bajo el mínimo
        ax2.set_ylim(y_bottom, y_top)
        ax2.set_yticks([])
        ax2.spines[['right', 'top', 'left', 'bottom']].set_visible(False)

        # Ancho de barra dinámico
        hueco = 0.1
        ancho = 1.0 - 2 * hueco

        # Tamaño de fuente
        fig              = ax.get_figure()
        ax_width_inches  = ax.get_position().width * fig.get_figwidth()
        x_range          = N + 1.0
        bar_width_inches = (ancho / x_range) * ax_width_inches
        chars            = len('EQ +99.9 >= +99.9 Tra')
        font_barra       = int((bar_width_inches * 72) / (chars * 0.6) * 1.4)
        font_barra       = max(6, min(font_barra, 13))

        # -- Barras de trayectoria --
        for k, tra in enumerate(trayectoria, start=1):
            ax2.bar(
                k, tra,
                width=ancho,
                color=self._COLOR_TRAYECTORIA,
                alpha=0.85,
                zorder=2,
            )

            eq_a   = solucion.eq(k, 'a')
            cumple = eq_a >= tra
            color_txt = self._COLOR_TRAYECTORIA_OK if cumple else self._COLOR_TRAYECTORIA_FAIL
            simbolo   = '>=' if cumple else '<'
            texto     = f'EQ {eq_a:+.2f} {simbolo} {tra:+.2f} Tra'

            ax2.text(
                k, max_val * 0.05,
                texto,
                ha='center', va='bottom',
                fontsize=font_barra,
                color=color_txt,
                fontweight='bold',
                zorder=3,
            )

        # -- Línea EQ acierto --
        ax2.plot(
            ks, eq_aciertos,
            color=self._COLOR_EQ_ACIERTO,
            linewidth=1.5,
            linestyle='-',
            zorder=4,
            label='EQ acierto',
        )
        for k, eq in zip(ks, eq_aciertos):
            color_punto = self._COLOR_TRAYECTORIA_OK if eq >= 0 else self._COLOR_TRAYECTORIA_FAIL
            ax2.plot(k, eq, marker='D', markersize=6,
                     color=color_punto, zorder=5)

        # -- Línea EQ fallo --
        ax2.plot(
            ks, eq_fallos,
            color=self._COLOR_EQ_FALLO,
            linewidth=1.5,
            linestyle='-',
            zorder=4,
            label='EQ fallo',
        )
        for k, eq in zip(ks, eq_fallos):
            color_punto = self._COLOR_TRAYECTORIA_OK if eq >= 0 else self._COLOR_TRAYECTORIA_FAIL
            ax2.plot(k, eq, marker='D', markersize=6,
                     color=color_punto, zorder=5)

        # Línea horizontal en y=0 para referencia
        ax2.axhline(0, color='#90A4AE', linewidth=0.8, linestyle=':', zorder=1)

    # ──────────────────────────────────────────────────────────────────
    # Panel inferior: posiciones
    # ──────────────────────────────────────────────────────────────────

    def _dibujar_posiciones(
        self,
        ax: plt.Axes,
        problema: ProblemaSolver,
        solucion: ResultadoSolver,
    ) -> None:
        N = problema.n

        posiciones_activas = [
            p for p in solucion.posiciones
            if p.lotes_apertura > 1e-9
        ]

        if not posiciones_activas:
            ax.set_visible(False)
            return

        for fila, pos in enumerate(posiciones_activas):
            self._dibujar_posicion(ax, pos, fila, N)

        ax.set_xlim(-0.5, N + 0.5)
        ax.set_ylim(-1, len(posiciones_activas))
        ax.set_xticks(range(N + 1))
        ax.set_xticklabels([f'k={k}' for k in range(N + 1)], fontsize=10)
        ax.set_yticks([])
        ax.set_title('Posiciones abiertas y cierres', fontsize=14)
        ax.spines[['left', 'right', 'top', 'bottom']].set_visible(False)

        leyenda = [
            mpatches.Patch(color=self._COLOR_COMPRA, label='Compra'),
            mpatches.Patch(color=self._COLOR_VENTA,  label='Venta'),
        ]
        ax.legend(handles=leyenda, loc='upper right', fontsize=10)

    def _dibujar_posicion(
        self,
        ax: plt.Axes,
        pos: PosicionResultado,
        fila: int,
        N: int,
    ) -> None:
        from collections import defaultdict

        color      = self._COLOR_COMPRA if pos.tipo == 'compra' else self._COLOR_VENTA
        tipo_letra = 'C' if pos.tipo == 'compra' else 'V'

        x_apertura   = -0.5 if pos.instante_apertura < 0 else float(pos.instante_apertura)
        x_cierre_max = (
            max(c.instante for c in pos.cierres)
            if pos.cierres else x_apertura
        )
        y = float(fila)

        ax.plot([x_apertura, x_cierre_max], [y, y],
                color=color, linewidth=2.5, solid_capstyle='round', zorder=2)

        ax.scatter([x_apertura], [y], s=60, color=color,
                   zorder=4, edgecolors='white', linewidths=1.0)

        sufijo = ' (past)' if pos.instante_apertura < 0 else ''
        ax.text(x_apertura, y + 0.12,
                f'{tipo_letra} {pos.lotes_apertura:.2f}{sufijo}',
                ha='left', va='bottom',
                fontsize=self._FONT_POSICION, color=color, fontweight='bold')

        cierres_por_instante = defaultdict(list)
        for cierre in pos.cierres:
            cierres_por_instante[cierre.instante].append(cierre)

        for instante, cierres in cierres_por_instante.items():
            xc = 0.0 if instante == 0 else float(instante)

            hay_acierto = any(c.escenario == 'a' for c in cierres)
            es_k0       = instante == 0
            linestyle   = '-' if (hay_acierto or es_k0) else '--'
            marca_color = self._COLOR_K0 if es_k0 else (
                self._COLOR_ACIERTO if hay_acierto else self._COLOR_FALLO
            )

            ax.plot([xc, xc], [y - 0.07, y + 0.07],
                    color=marca_color, linewidth=1.5,
                    linestyle=linestyle, zorder=3)

            aciertos = [c for c in cierres if c.escenario == 'a']
            for offset, cierre in enumerate(aciertos):
                ax.text(xc, y + 0.10 + offset * 0.18,
                        f'{cierre.lotes:.2f}',
                        ha='center', va='bottom',
                        fontsize=self._FONT_POSICION, color=self._COLOR_ACIERTO)

            fallos = [c for c in cierres if c.escenario == 'f']
            for offset, cierre in enumerate(fallos):
                ax.text(xc, y - 0.10 - offset * 0.18,
                        f'{cierre.lotes:.2f}',
                        ha='center', va='top',
                        fontsize=self._FONT_POSICION, color=self._COLOR_FALLO)

            sin_escenario = [c for c in cierres if c.escenario is None]
            for offset, cierre in enumerate(sin_escenario):
                ax.text(xc, y - 0.10 - offset * 0.18,
                        f'{cierre.lotes:.2f}',
                        ha='center', va='top',
                        fontsize=self._FONT_POSICION, color=self._COLOR_K0)
