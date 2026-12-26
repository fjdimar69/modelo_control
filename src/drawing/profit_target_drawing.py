"""SPEC-012E: presentación de registros, sin consultar Market ni decidir umbrales."""

import math
from dataclasses import replace
from decimal import Decimal

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from tracking.contracts import Event


class ProfitTargetDrawing:
    def draw(self, registros, *, indices=None, titulo='ProfitTarget — ciclos y equity real',
             mostrar=True, guardar_en=None):
        """U procede de la configuración capturada; los eventos, de sus registros.

        ``None`` conserva un instante ausente. Las fases de reinicio comparten
        exactamente x=i; sólo se desplaza el texto de las anotaciones.
        """
        registros = tuple(registros)
        xs = list(indices) if indices is not None else [
            r.indice_logico if r is not None else i for i, r in enumerate(registros)]
        if len(xs) != len(registros):
            raise ValueError('Debe existir un índice por registro.')
        us = set()
        for r in registros:
            if r is not None:
                policy = dict(r.configuracion).get('policy')
                if policy is not None:
                    u = dict(policy[1]).get('U')
                    if isinstance(u, Decimal) and u.is_finite() and u > 0:
                        us.add(u)
        if len(us) != 1:
            raise ValueError('Se requiere un U único, positivo y capturado en los registros.')
        u = us.pop()
        def eq(r, fase):
            value = None if r is None else getattr(r, fase).eq_real
            return float(value) if value is not None and value.is_finite() else math.nan
        before, after = [eq(r, 'antes') for r in registros], [eq(r, 'despues') for r in registros]
        fig, ax = plt.subplots(figsize=(16, 8))
        ax.set_title(titulo)
        ax.plot(xs, before, 'o-', color='#1565C0', label='EQ real antes de decidir', zorder=4)
        ax.plot(xs, after, 's--', color='#757575', label='EQ real después de operar', zorder=3)
        cycles = {}
        for x, r in zip(xs, registros):
            if r is None:
                ax.annotate('Sin registro', (x, .98), xycoords=('data', 'axes fraction'),
                            ha='center', va='top', color='#B71C1C')
                continue
            for c in (r.ciclo_antes, r.ciclo_despues):
                if c is not None:
                    cycles[c.id] = (c, x)
            old, new = r.ciclo_antes, r.ciclo_despues
            if new is not None and (old is None or old.id != new.id):
                if old is not None:
                    cycles[old.id] = (replace(old, estado='terminado'), x)
                # La referencia procede de la fase real anterior al nuevo k=0.
                ax.scatter([x], [float(new.eq_referencia)], marker='D', s=45,
                           color='#00897B', zorder=5)
                ax.annotate(f'{new.id.rsplit(":", 1)[-1]} inicio; ref={new.eq_referencia}',
                            (x, float(new.eq_referencia)), xytext=(5, -28),
                            textcoords='offset points', fontsize=8,
                            arrowprops={'arrowstyle': '-', 'color': '#00897B'})
            if r.error:
                ax.annotate('ERROR: datos parciales', (x, .92),
                            xycoords=('data', 'axes fraction'), color='#B71C1C', fontsize=8)
            check = r.comprobacion_umbral
            event = r.observacion.evento
            decision = r.decision
            liquidation = any(p.fase == 'liquidado' for p in r.fases)
            if event == Event.FAILURE:
                label, color, marker = 'Fallo · sin comprobar U', '#C62828', 'x'
            elif check is not None:
                label = 'Acierto · U comprobado' + (' · LIQUIDADO' if liquidation else '')
                color, marker = '#2E7D32', '*'
            elif event == Event.SUCCESS:
                label, color, marker = 'Acierto', '#2E7D32', 'o'
            else:
                label, color, marker = event.value, '#616161', 'o'
            if decision is not None and decision.accion.value == 'reoptimize':
                label += ' · reoptimizar'
            if math.isfinite(eq(r, 'antes')):
                ax.scatter([x], [eq(r, 'antes')], color=color, marker=marker, s=75, zorder=6)
                ax.annotate(label, (x, eq(r, 'antes')), xytext=(0, 20 + 13 * (int(x) % 2)),
                            textcoords='offset points', ha='center', fontsize=8,
                            arrowprops={'arrowstyle': '-', 'color': color})
        for j, (c, end) in enumerate(cycles.values()):
            name = c.id.rsplit(':', 1)[-1]
            ref, target = float(c.eq_referencia), float(c.eq_referencia + u)
            ax.hlines(ref, c.origen_logico, end, colors='#00897B', linestyles='--',
                      label='EQ_ref por ciclo' if j == 0 else None)
            ax.hlines(target, c.origen_logico, end, colors='#EF6C00', linestyles=':',
                      label='Objetivo EQ_ref + U' if j == 0 else None)
            ax.scatter([c.origen_logico], [target], color='#EF6C00', marker='|', s=100)
            state = 'abierto al finalizar' if c.estado == 'activo' else c.estado
            # El evento está en el extremo: rotular el tramo en su centro evita
            # superponer objetivo y liquidación cuando hay reinicios consecutivos.
            label_x = (c.origen_logico + end) / 2
            ax.annotate(f'{name} · {state} · objetivo={c.eq_referencia + u}',
                        (label_x, target), xytext=(0, 8),
                        textcoords='offset points', ha='center' if end > c.origen_logico else 'right',
                        fontsize=8, color='#BF5600')
        ax.set_xlabel('Instante real lógico i (fases coincidentes conservan el mismo i)')
        ax.set_ylabel('Equity real (puntos_lote)')
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.grid(alpha=.25)
        ax.margins(x=.12, y=.28)
        ax.legend(loc='best', fontsize=9)
        fig.tight_layout()
        if guardar_en is not None:
            fig.savefig(guardar_en, dpi=150)
        if mostrar:
            plt.show()
        return fig
