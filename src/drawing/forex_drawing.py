import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
from decimal import Decimal
import math
from typing import Optional

from lp_model.resultado import ProblemaSolver, ResultadoSolver, PosicionResultado


class ForexDrawing:
    """
    Dibuja el problema y la solución de DifferencesSolver en dos paneles:

    Panel superior — Árbol de precios a escala real y comparaciones de equity:
        · Eje Y izquierdo  = precio bid real.
        · Eje Y derecho    = equity (unidades del modelo).
        · Línea sólida entre nodos de acierto.
        · Línea punteada hacia los nodos de fallo.
        · Precio en una línea encima del nodo; BN/PL/EQ en una línea debajo.
        · Curvas EQ y dos filas: acierto arriba, fallo debajo, en k=1..N.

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
    # Gris para ausencia, entradas ignoradas o cumplimiento no evaluable.
    _COLOR_TRAYECTORIA      = '#616161'   # gris neutro legible sobre blanco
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
        *,
        escenario_trayectoria: Optional[str] = None,
        tolerancia_equity: float = 1e-6,
    ) -> plt.Figure:
        """Dibuja ambas entradas sin inferir qué restricciones aplica el modelo.

        Los metadatos de problema prevalecen sobre escenario_trayectoria.
        Este parámetro histórico solo declara un suelo si el productor no
        proporciona metadatos; no acredita precisión de EQ por sí mismo.
        tolerancia_equity es la tolerancia de comparación, no un ajuste al LP.
        """
        if escenario_trayectoria not in (None, 'a', 'f'):
            raise ValueError('escenario_trayectoria debe ser None, a o f')
        if not math.isfinite(tolerancia_equity) or tolerancia_equity < 0:
            raise ValueError('tolerancia_equity debe ser finita y no negativa')
        if solucion is None:
            raise ValueError('No hay solución para dibujar; revise el error o estado del solver')
        fig, (ax_precios, ax_posiciones) = plt.subplots(
            nrows=2,
            figsize=(max(14, problema.n * 5 + 3), 14),
            gridspec_kw={'height_ratios': [4, 2]},
        )
        fig.suptitle(titulo, fontsize=16, fontweight='bold')

        self._dibujar_precios(ax_precios, problema, solucion, legible=True)
        self._dibujar_posiciones(ax_posiciones, problema, solucion)
        self._dibujar_trayectoria(ax_precios, problema, solucion, problema.n,
                                  escenario_trayectoria, tolerancia_equity)

        # Reservar ancho según textos reales, incluidos motivos y tolerancia.
        # Las coordenadas de las filas no dependen de la escala de equity.
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        textos = fig.axes[2].texts
        ancho_texto = max((t.get_window_extent(renderer).width for t in textos), default=0)
        ancho_columna = ax_precios.get_window_extent(renderer).width / (problema.n + 1)
        if ancho_texto + 24 > ancho_columna:
            fig.set_figwidth(fig.get_figwidth() * (ancho_texto + 24) / ancho_columna)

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
    # Panel superior: árbol de precios y banda de equity
    # ──────────────────────────────────────────────────────────────────

    def _dibujar_precios(
        self,
        ax: plt.Axes,
        problema: ProblemaSolver,
        solucion: ResultadoSolver,
        legible: bool = False,
    ) -> None:
        N   = problema.n
        coo = self._coordenadas(problema)

        font_precio   = self._font_size(self._FONT_PRECIO_BASE,   N)
        font_magnitud = self._font_size(self._FONT_MAGNITUD_BASE, N)
        if legible:
            font_precio = font_magnitud = 12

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
            # Las etiquetas salen hacia el exterior de cada pareja.
            direccion = 1
            if legible and k > 0:
                otro = 'f' if s == 'a' else 'a'
                otro_y = coo[(k, otro)][1]
                direccion = 1 if yn > otro_y or (yn == otro_y and s == 'a') else -1
            if legible:
                ax.annotate(etiqueta, (xn, yn), xytext=(0, direccion * 14),
                            textcoords='offset points', ha='center',
                            va='bottom' if direccion > 0 else 'top',
                            fontsize=font_precio, color=color, fontweight='bold')
            else:
                ax.text(xn, yn + offset_txt, etiqueta, ha='center', va='bottom',
                        fontsize=font_precio, color=color, fontweight='bold')

            # Magnitudes en una sola línea
            if k == 0:
                texto = f'BN={solucion.bn0:+.2f}  PL={solucion.pl0:+.2f}  EQ={solucion.eq0:+.2f}'
                if legible:
                    texto = texto.replace('  ', '\n')
                    ax.annotate(texto, (xn, yn), xytext=(0, 32),
                                textcoords='offset points', ha='center', va='bottom',
                                fontsize=font_magnitud, color=self._COLOR_K0)
                else:
                    ax.text(xn, yn - offset_txt, texto, ha='center', va='top',
                            fontsize=font_magnitud, color=self._COLOR_K0)
            else:
                mag   = solucion.magnitudes[(k, s)]
                texto = f'BN={mag.bn:+.2f}  PL={mag.pl:+.2f}  EQ={mag.eq:+.2f}'
                if legible:
                    texto = texto.replace('  ', '\n')
                    ax.annotate(texto, (xn, yn), xytext=(0, direccion * 32),
                                textcoords='offset points', ha='center',
                                va='bottom' if direccion > 0 else 'top',
                                fontsize=font_magnitud, color=color)
                else:
                    ax.text(xn, yn - offset_txt, texto, ha='center', va='top',
                            fontsize=font_magnitud, color=color)

        _nodo(0, None)
        for k in range(1, N + 1):
            _nodo(k, 'a')
            _nodo(k, 'f')

        ax.set_xlim(-0.5, N + 0.5)
        ax.set_ylim(y_min - margen_y, y_max + margen_y)
        if legible:
            ax.set_ylim(y_min - rango_y * 4, y_max + rango_y * .9)
        ax.set_xticks(range(N + 1))
        ax.set_xticklabels([f'k={k}' for k in range(N + 1)], fontsize=10)
        ax.yaxis.set_major_formatter(plt.FormatStrFormatter('%.5f'))
        ax.tick_params(axis='y', labelsize=9)
        ax.set_title('Árbol de precios, magnitudes y trayectorias', fontsize=14)
        ax.spines[['right', 'top']].set_visible(False)
        ax.grid(axis='y', linestyle=':', linewidth=0.5, alpha=0.4)

        leyenda = [
            Line2D([0], [0], color=self._COLOR_ACIERTO,     lw=2,   label='Acierto (precio)'),
            Line2D([0], [0], color=self._COLOR_FALLO,       lw=1.5, linestyle='--', label='Fallo (precio)'),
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
        escenario: Optional[str] = None,
        tolerancia: float = 1e-6,
    ) -> None:
        """Curvas y filas separadas, sin comparación de trayectoria en raíz."""
        trayectorias = {'a': problema.trayectoria_acierto, 'f': problema.trayectoria_fallo}
        uso = problema.uso_trayectorias
        if uso is None:
            uso = {escenario: 'suelo'} if escenario is not None else {}
        for lado, trayectoria in trayectorias.items():
            if trayectoria is not None and len(trayectoria) != N:
                raise ValueError(f'La trayectoria de {lado} debe tener N valores o ser None')
        ks = list(range(1, N + 1))
        aciertos = [self._equity_visual(solucion.magnitudes[k, 'a']) for k in ks]
        fallos = [self._equity_visual(solucion.magnitudes[k, 'f']) for k in ks]
        valores = aciertos + fallos + [0.0]
        if not all(math.isfinite(v) for v in valores):
            raise ValueError('Los equities dibujados deben ser finitos')
        minimo, maximo = min(valores), max(valores)
        rango = max(maximo - minimo, 1.0)
        ax2 = ax.twinx()
        ax2.set_ylim(minimo - rango * 1.25, minimo + rango * 3)
        ax2.set_yticks([])
        ax2.set_ylabel('Equity (unidades del modelo)', fontsize=10)
        ax2.spines[['right', 'top', 'left', 'bottom']].set_visible(False)
        ax2.plot(ks, aciertos, color=self._COLOR_EQ_ACIERTO, marker='D',
                 markersize=4, linewidth=1.2)
        ax2.plot(ks, fallos, color=self._COLOR_EQ_FALLO, marker='D',
                 markersize=4, linewidth=1.2)
        for k in ks:
            for lado, fila in (('a', .13), ('f', .04)):
                trayectoria = trayectorias[lado]
                valor = None if trayectoria is None else trayectoria[k - 1]
                texto, color = self._comparacion(
                    lado, solucion.magnitudes[k, lado], valor,
                    uso.get(lado, 'desconocido'), tolerancia)
                ax2.text(k, fila, texto, transform=ax2.get_xaxis_transform(),
                         ha='center', va='center', fontsize=10, color=color,
                         gid='comparacion-trayectoria')
        ax2.axhline(0, color='#90A4AE', linewidth=.6, linestyle=':')

    @staticmethod
    def _equity_visual(magnitud):
        return magnitud.eq if magnitud.eq_sin_redondear is None else magnitud.eq_sin_redondear

    def _comparacion(self, lado, magnitud, valor, uso, tolerancia):
        eq = self._equity_visual(magnitud)
        prefijo = f'EQ{lado} {eq:+.2f}'
        neutro = self._COLOR_TRAYECTORIA
        if valor is None:
            return f'{prefijo} · T{lado} - (sin trayectoria)', neutro
        if not math.isfinite(valor):
            raise ValueError(f'La trayectoria de {lado} contiene un valor no finito')
        valores = f'{prefijo} · T{lado} {valor:.2f}'
        if uso == 'ignorada':
            return f'{valores} (ignorada)', neutro
        if uso != 'suelo':
            motivo = 'uso desconocido' if uso == 'desconocido' else f'criterio: {uso}'
            return f'{valores}\n(no evaluable: {motivo})', neutro
        if magnitud.eq_sin_redondear is None:
            return f'{valores}\n(no evaluable: EQ redondeada)', neutro
        cumple = eq >= valor - tolerancia
        simbolo = '>=' if cumple else '<'
        # No mostrar dos números iguales unidos por '<' debido al redondeo.
        precision = 2
        while not cumple and round(eq, precision) >= round(valor, precision) and precision < 16:
            precision += 1
        if not cumple and round(eq, precision) >= round(valor, precision):
            texto = f'EQ{lado} {eq:+.17g} {simbolo} T{lado} {valor:.17g}'
        else:
            texto = f'EQ{lado} {eq:+.{precision}f} {simbolo} T{lado} {valor:.{precision}f}'
        if cumple and eq < valor:
            texto += f' (tol {tolerancia:g})'
        color = self._COLOR_TRAYECTORIA_OK if cumple else self._COLOR_TRAYECTORIA_FAIL
        return texto, color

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
