"""Visualización genérica de árboles de escenarios (fase 2).

Dependencias: matplotlib y el paquete tree. No conoce controladores,
optimizadores, Market ni estrategias financieras.

Uso::
    from drawing.arbol_drawing import ArbolDrawing
    fig = ArbolDrawing().draw(arbol, mostrar=True)
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Tuple, Union

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch

from tree.arbol import Arbol

Ruta = Union[str, Path]


class ArbolDrawing:
    """Dibuja topología, nodos y cotizaciones de cualquier ``tree.Arbol``.

    - Los estados que comparten precio se dibujan POR SEPARADO.
    - Ordena las hojas según el orden que devuelve Arbol.hojas().
    - Pone el instante k en el eje horizontal y cada circuito a distinta altura.
    - No modifica ni el árbol ni las probabilidades.
    """

    def draw(
        self,
        arbol: Arbol,
        titulo: Optional[str] = None,
        *,
        mostrar: bool = True,
        guardar_en: Optional[Ruta] = None,
        mostrar_precios: bool = True,
        mostrar_ramas: bool = True,
    ) -> Figure:
        """Representa un árbol y opcionalmente abre una ventana y/o guarda PNG.

        ``mostrar=True`` llama a ``plt.show()``: en un entorno gráfico la
        prueba se detiene hasta que se cierre la ventana. Para CI/headless,
        usar ``mostrar=False`` y, si se desea, ``guardar_en=...``.
        Retorna Figure para poder inspeccionarla o cerrarla en los tests.
        """
        if not isinstance(arbol, Arbol):
            raise TypeError("arbol debe ser una instancia de tree.arbol.Arbol.")
        arbol.validar()

        hojas = arbol.hojas()
        if not hojas:
            raise ValueError("El árbol no contiene hojas.")

        # Coordenadas: hojas equiespaciadas; cada padre entre sus hijos.
        ys: Dict[str, float] = {
            nodo.id: (len(hojas) - 1) / 2.0 - i
            for i, nodo in enumerate(hojas)
        }

        def posicion_vertical(id_nodo: str) -> float:
            if id_nodo not in ys:
                hijos = arbol.hijos(id_nodo)
                ys[id_nodo] = sum(posicion_vertical(h.id) for h in hijos) / len(hijos)
            return ys[id_nodo]

        posicion_vertical(arbol.raiz.id)
        coordenadas: Dict[str, Tuple[float, float]] = {
            nodo.id: (float(nodo.instante), posicion_vertical(nodo.id))
            for nodo in arbol.nodos
        }

        max_k = max(nodo.instante for nodo in arbol.nodos)
        cantidad_hojas = len(hojas)
        fig_ancho = max(10.8, 3.1 * (max_k + 1))
        fig_alto = max(5.0, 1.6 * cantidad_hojas + 1.5)
        fig, ax = plt.subplots(figsize=(fig_ancho, fig_alto))
        fig.patch.set_facecolor("#ffffff")
        ax.set_facecolor("#ffffff")
        ax.set_axis_off()

        # Todas las ramas van detrás de las cajas de los estados.
        for rama in arbol.ramas:
            x0, y0 = coordenadas[rama.origen]
            x1, y1 = coordenadas[rama.destino]
            color = "#337f71" if rama.etiqueta.lower() in ("sube", "acierto") else "#b57942"
            flecha = FancyArrowPatch(
                (x0, y0), (x1, y1),
                arrowstyle="-|>", mutation_scale=12,
                linewidth=1.7, color=color,
                shrinkA=40, shrinkB=40, zorder=1,
            )
            ax.add_patch(flecha)

            if mostrar_ramas:
                texto_rama = rama.etiqueta
                if rama.probabilidad_condicional is not None:
                    p = f"p={rama.probabilidad_condicional}"
                    texto_rama = f"{texto_rama}  {p}" if texto_rama else p
                if texto_rama:
                    fraccion = 0.56
                    xm = x0 + (x1 - x0) * fraccion
                    ym = y0 + (y1 - y0) * fraccion
                    # Desplazamiento leve para evitar escribir sobre la flecha.
                    offset = 0.12 if (y1 >= y0) else -0.12
                    ax.text(
                        xm, ym + offset, texto_rama,
                        fontsize=8.2, ha="center", va="center", color=color,
                        bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.86),
                        zorder=2,
                    )

        for nodo in arbol.nodos:
            x, y = coordenadas[nodo.id]
            es_raiz = nodo.id == arbol.raiz.id
            es_hoja = not arbol.hijos(nodo.id)
            fondo = "#e2eefb" if es_raiz else ("#f1f4f8" if es_hoja else "#e7f4ee")
            borde = "#25639c" if es_raiz else ("#697887" if es_hoja else "#237b68")

            lineas = [nodo.id, nodo.nombre_precio]
            if mostrar_precios and nodo.precio is not None:
                lineas += [f"Bid {nodo.precio.bid:.5f}", f"Ask {nodo.precio.ask:.5f}"]
            ax.text(
                x, y, "\n".join(lineas),
                ha="center", va="center", fontsize=9.3, color="#142537",
                linespacing=1.3, fontweight="normal", zorder=3,
                bbox=dict(boxstyle="round,pad=0.60", facecolor=fondo, edgecolor=borde, linewidth=1.5),
            )

        # Encabezado de cada instante (facilita comprobar el horizonte).
        for k in sorted({n.instante for n in arbol.nodos}):
            ax.text(float(k), (cantidad_hojas - 1) / 2.0 + 0.75,
                    f"k = {k}", fontsize=10, fontweight="bold",
                    ha="center", va="center", color="#4c6275")

        ax.set_xlim(-0.55, max_k + 0.55)
        ax.set_ylim(-(cantidad_hojas - 1) / 2.0 - 0.8,
                    (cantidad_hojas - 1) / 2.0 + 1.15)
        ax.set_title(titulo or arbol.nombre or "Árbol", fontsize=14, fontweight="bold", pad=16)
        fig.tight_layout(pad=1.3)

        if guardar_en is not None:
            ruta = Path(guardar_en)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(ruta, dpi=155, bbox_inches="tight")
        if mostrar:
            plt.show()
        return fig
