import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from typing import List, Optional

from mcpa.estado import EstadoControlador


class EquityDrawing:
    """
    Gráficas de equity y beneficio neto del backtest.

    draw_evolucion            : Evolución temporal en un único panel:
                                BN acumulado (barras), EQ y PL (líneas).
    draw_trayectoria_instante : Trayectoria de referencia vs EQ real en un instante.
    """

    _COLOR_EQ_REAL     = '#2196F3'   # azul
    _COLOR_EQ_ESPERADO = '#FF9800'   # naranja
    _COLOR_TRAYECTORIA = '#9C27B0'   # morado
    _COLOR_PL          = '#FF9800'   # naranja
    _COLOR_BN_POS      = '#43A047'   # verde  (BN acumulado positivo)
    _COLOR_BN_NEG      = '#F44336'   # rojo   (BN acumulado negativo)
    _COLOR_EQ_ACIERTO  = '#4CAF50'   # verde claro
    _COLOR_EQ_FALLO    = '#F44336'   # rojo

    def draw_evolucion(
        self,
        estados: List[EstadoControlador],
        mostrar: bool = True,
        guardar_en: Optional[str] = None,
    ) -> plt.Figure:
        """
        Dibuja la evolución temporal del backtest en un único panel.

        · BN acumulado   : barras verdes/rojas semitransparentes (fondo).
        · EQ después     : línea azul (eq_despues_operar).
        · PL             : línea naranja discontinua (pl_despues_operar).

        Parameters
        ----------
        estados    : Lista de EstadoControlador del controlador, en orden temporal.
        mostrar    : Si True llama a plt.show().
        guardar_en : Ruta opcional donde guardar la figura (PNG/SVG…).
        """
        # ── Extraer series ─────────────────────────────────────────────
        instantes = [e.instante for e in estados]

        eq_despues = [
            float(e.eq_despues_operar) if e.eq_despues_operar is not None else 0.0
            for e in estados
        ]

        pl_despues = [
            float(e.pl_despues_operar) if e.pl_despues_operar is not None else 0.0
            for e in estados
        ]

        bn_acumulado: List[float] = []
        acum = 0.0
        for e in estados:
            acum += float(e.bn_al_cerrar) if e.bn_al_cerrar is not None else 0.0
            bn_acumulado.append(acum)

        # ── Figura con un único panel ──────────────────────────────────
        fig, ax = plt.subplots(figsize=(14, 6))
        fig.suptitle('Evolución del Backtest', fontsize=13, fontweight='bold')

        # ── Barras: BN acumulado (fondo, semitransparente) ────────────
        bar_colors = [
            self._COLOR_BN_POS if v >= 0 else self._COLOR_BN_NEG
            for v in bn_acumulado
        ]
        ax.bar(
            instantes, bn_acumulado,
            color=bar_colors, alpha=0.35,
            label='BN acumulado',
            zorder=1,
        )

        # ── Línea: Equity después de operar ───────────────────────────
        ax.plot(
            instantes, eq_despues,
            color=self._COLOR_EQ_REAL, linewidth=2,
            marker='o', markersize=4,
            label='EQ después de operar',
            zorder=3,
        )

        # ── Línea: Profit/Loss flotante ────────────────────────────────
        ax.plot(
            instantes, pl_despues,
            color=self._COLOR_PL, linewidth=1.5,
            marker='s', markersize=3, linestyle='--',
            label='PL flotante',
            zorder=2,
        )

        # ── Referencia y=0 ────────────────────────────────────────────
        ax.axhline(y=0, color='#BDBDBD', linewidth=1, linestyle=':')

        # ── Ejes y leyenda ─────────────────────────────────────────────
        ax.set_xlabel('Instante')
        ax.set_ylabel('Valor (pips × lotes)')
        ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.2f'))
        ax.grid(True, linestyle='--', alpha=0.3, zorder=0)
        ax.legend(fontsize=9)

        step = max(1, len(instantes) // 10)
        ax.set_xticks(instantes[::step])

        plt.tight_layout()

        if guardar_en:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show(block=True)

        return fig

    def draw_trayectoria_instante(
        self,
        instante: int,
        eq_real: float,
        trayectoria_acierto: List[float],
        trayectoria_fallo: List[float],
        eq_acierto: Optional[List[float]] = None,
        eq_fallo: Optional[List[float]] = None,
        mostrar: bool = True,
        guardar_en: Optional[str] = None,
    ) -> plt.Figure:
        """
        Dibuja las trayectorias de acierto y fallo del instante actual junto al EQ real,
        y opcionalmente las equities del solver en ambos escenarios.

        Parameters
        ----------
        instante    : Índice temporal actual.
        eq_real     : Equity real en k=0.
        trayectoria_acierto : Lista de N valores tray_acierto[1..N].
        trayectoria_fallo : Lista de N valores tray_fallo[1..N].
        eq_acierto  : EQ del solver en escenario acierto k=1..N (opcional).
        eq_fallo    : EQ del solver en escenario fallo k=1..N (opcional).
        """
        n = max(len(trayectoria_acierto), len(trayectoria_fallo))
        idx = list(range(1, n + 1))

        fig, ax = plt.subplots(figsize=(9, 5))
        fig.suptitle(
            f'Instante k={instante} — Trayectorias vs EQ real',
            fontsize=13, fontweight='bold',
        )

        # EQ real en k=0
        ax.scatter(
            [0], [eq_real],
            color=self._COLOR_EQ_REAL, s=80, zorder=5,
            label=f'EQ real = {eq_real:.2f}'
        )

        # Trayectoria de acierto
        if trayectoria_acierto:
            idx_a = list(range(1, len(trayectoria_acierto) + 1))
            ax.plot(
                [0] + idx_a, [eq_real] + trayectoria_acierto,
                color='#2E7D32', linewidth=2, marker='o', markersize=5,
                label='Trayectoria acierto'
            )

        # Trayectoria de fallo
        if trayectoria_fallo:
            idx_f = list(range(1, len(trayectoria_fallo) + 1))
            ax.plot(
                [0] + idx_f, [eq_real] + trayectoria_fallo,
                color='#C62828', linewidth=2, marker='o', markersize=5,
                label='Trayectoria fallo'
            )

        # EQ en escenario acierto (solver)
        if eq_acierto:
            idx_eq_a = list(range(1, len(eq_acierto) + 1))
            ax.plot(
                [0] + idx_eq_a, [eq_real] + eq_acierto,
                color=self._COLOR_EQ_ACIERTO, linewidth=1.5,
                marker='^', markersize=6, linestyle='--',
                label='EQ acierto (solver)'
            )

        # EQ en escenario fallo (solver)
        if eq_fallo:
            idx_eq_f = list(range(1, len(eq_fallo) + 1))
            ax.plot(
                [0] + idx_eq_f, [eq_real] + eq_fallo,
                color=self._COLOR_EQ_FALLO, linewidth=1.5,
                marker='v', markersize=6, linestyle='--',
                label='EQ fallo (solver)'
            )

        ax.axhline(y=0, color='#BDBDBD', linewidth=1, linestyle=':')
        ax.set_xlabel('k (horizonte)')
        ax.set_ylabel('Equity (pips × lotes)')
        ax.set_xticks([0] + idx)
        ax.set_xticklabels(['k=0'] + [f'k={k}' for k in idx])
        ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.2f'))
        ax.grid(True, linestyle='--', alpha=0.3)
        ax.legend(fontsize=9)
        plt.tight_layout()

        if guardar_en:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show(block=True)

        return fig
