"""Visualizacion de la solucion de TripsSolver.

Inspirado en ForexDrawing:
    - Panel superior: arbol de precios (bid real frente a instante) y magnitudes.
    - Panel inferior: aperturas y cierres parciales en un eje temporal.

No escribe ficheros. Devuelve las figuras de Matplotlib, que se pueden
ampliar y guardar manualmente desde su ventana.

Formato esperado de ResultadoTrips (trips_solver.py):
    resultado.nodos: dict[id, ResultadoNodoTrip]
    resultado.caminos: list[list[id]]
    Nodo: id, padre, instante, nombre_precio, bid, ask,
          magnitudes {'PLa', 'PLd', 'delta_BN', 'BN', 'EQa', 'EQd'},
          operaciones [OperacionTrip(tipo, posicion, lotes, precio)]
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


class DibujadorTrips:
    COLOR_SUBIDA = "#1976D2"
    COLOR_BAJADA = "#D32F2F"
    COLOR_RAIZ = "#546E7A"
    COLOR_COMPRA = "#2E7D32"
    COLOR_VENTA = "#EF6C00"
    COLOR_CIERRE = "#37474F"
    COLOR_TEXTO = "#263238"

    def __init__(
        self,
        font_precio: int = 16,
        font_magnitud: int = 16,
        font_posicion: int = 16,
        font_cierre: int = 15,
        font_ejes: int = 13,
    ) -> None:
        self.font_precio = font_precio
        self.font_magnitud = font_magnitud
        self.font_posicion = font_posicion
        self.font_cierre = font_cierre
        self.font_ejes = font_ejes

    @staticmethod
    def _es_apertura(op) -> bool:
        return str(op.tipo).upper().startswith("ABRIR")

    @staticmethod
    def _es_cierre(op) -> bool:
        return str(op.tipo).upper().startswith("CERRAR")

    @staticmethod
    def _lado(op) -> str:
        tipo = str(op.tipo).upper()
        if "BUY" in tipo or "COMPRA" in tipo:
            return "buy"
        if "SELL" in tipo or "VENTA" in tipo:
            return "sell"
        raise ValueError(f"Operacion no reconocida: {op.tipo}")

    def _color_lado(self, lado: str) -> str:
        return self.COLOR_COMPRA if lado == "buy" else self.COLOR_VENTA

    @staticmethod
    def _nodos_visibles(resultado, camino: Optional[list[str]]):
        if camino is None:
            return sorted(
                resultado.nodos.values(),
                key=lambda nodo: (nodo.instante, float(nodo.bid), nodo.id),
            )
        return [resultado.nodos[nid] for nid in camino]

    @staticmethod
    def _magnitudes(nodo) -> str:
        m = nodo.magnitudes
        return (
            f"PLa={m['PLa']:+.2f}   PLd={m['PLd']:+.2f}\n"
            f"ΔBN={m['delta_BN']:+.2f}   BN={m['BN']:+.2f}\n"
            f"EQa={m['EQa']:+.2f}   EQd={m['EQd']:+.2f}"
        )
    
    @staticmethod
    def _ramas(nodos, resultado):
        visibles = {n.id for n in nodos}
        for nodo in nodos:
            if nodo.padre is not None and nodo.padre in visibles:
                yield resultado.nodos[nodo.padre], nodo

    @staticmethod
    def _clave_nodo_visual(nodo) -> tuple[int, str]:
        """Clave de colapso visual: mismo instante y mismo nombre de precio."""
        return int(nodo.instante), str(nodo.nombre_precio)

    def _nodos_colapsados(self, nodos):
        grupos = defaultdict(list)
        for nodo in nodos:
            grupos[self._clave_nodo_visual(nodo)].append(nodo)
        return grupos

    def _dibujar_precios(self, ax, resultado, nodos, es_camino: bool) -> None:
        # Colapsar estados equivalentes por (instante, nombre_precio)
        grupos = self._nodos_colapsados(nodos)
        representantes = {k: vs[0] for k, vs in grupos.items()}

        # Posición vertical exacta por precio bid (sin desplazamientos artificiales).
        # Así el máximo precio queda arriba y el mínimo abajo de la escala.
        y_draw = {
            clave: float(rep.bid)
            for clave, rep in representantes.items()
        }

        # Dibujar ramas (sin duplicar ramas visuales)
        ramas_visuales = set()
        for padre, hijo in self._ramas(nodos, resultado):
            kp = self._clave_nodo_visual(padre)
            kh = self._clave_nodo_visual(hijo)
            if kp != kh:
                ramas_visuales.add((kp, kh))

        for kp, kh in ramas_visuales:
            np = representantes[kp]
            nh = representantes[kh]
            sube = float(nh.bid) >= float(np.bid)
            ax.plot(
                [np.instante, nh.instante],
                [y_draw[kp], y_draw[kh]],
                color=self.COLOR_SUBIDA if sube else self.COLOR_BAJADA,
                linestyle="-" if sube else "--",
                lw=2.0,
                alpha=0.8,
                zorder=1,
            )

        precios_reales = [float(nodo.bid) for nodo in nodos]
        menor, mayor = min(precios_reales), max(precios_reales)
        amplitud = max(mayor - menor, 0.00010)
        margen = amplitud * (0.10 if es_camino else 0.15)
        ax.set_ylim(menor - margen, mayor + margen)

        # Dibujar un punto por estado visual con bid arriba y EQd abajo
        for clave, iguales in grupos.items():
            nodo = iguales[0]
            x, y = float(nodo.instante), y_draw[clave]

            ax.scatter(
                [x], [y], s=45, color=self.COLOR_TEXTO,
                edgecolors="white", linewidths=1.0, zorder=4,
            )

            ax.annotate(
                f"{float(nodo.bid):.5f}",
                xy=(x, y),
                xytext=(0, 8),
                textcoords="offset points",
                ha="center", va="bottom",
                fontsize=max(self.font_precio - 4, 7),
                color=self.COLOR_TEXTO,
                annotation_clip=False,
                zorder=5,
            )

            # Mantener el mismo orden para IDs y EQd
            ordenados = sorted(iguales, key=lambda z: z.id)

            # A la derecha del precio: IDs de estado representados en este nodo visual
            ids_ordenados = [n.id for n in ordenados]
            if len(ids_ordenados) >= 4:
                mitad = (len(ids_ordenados) + 1) // 2
                ids_estado = (
                    ", ".join(ids_ordenados[:mitad])
                    + "\n"
                    + ", ".join(ids_ordenados[mitad:])
                )
            else:
                ids_estado = ", ".join(ids_ordenados)
            ax.annotate(
                f"[{ids_estado}]",
                xy=(x, y),
                xytext=(0, 17),
                textcoords="offset points",
                ha="center", va="bottom",
                fontsize=max(self.font_precio - 5, 6),
                color=self.COLOR_TEXTO,
                annotation_clip=False,
                zorder=5,
            )

            eqds = [float(n.magnitudes["EQd"]) for n in ordenados]
            texto_eqd = f"EQd={eqds[0]:+.2f}" if len(eqds) == 1 else "EQd=" + " | ".join(f"{v:+.2f}" for v in eqds)
            ax.annotate(
                texto_eqd,
                xy=(x, y),
                xytext=(0, -12),
                textcoords="offset points",
                ha="center", va="top",
                fontsize=max(self.font_magnitud - 3, 7),
                color=self.COLOR_TEXTO,
                annotation_clip=False,
                zorder=5,
            )

        max_k = max(n.instante for n in nodos)
        ax.set_xlim(-0.65, max_k + 0.65)
        ax.set_xticks(range(max_k + 1))
        ax.set_xticklabels(
            [f"k={k}" for k in range(max_k + 1)],
            fontsize=self.font_ejes,
        )
        ax.yaxis.set_major_formatter(plt.FormatStrFormatter("%.5f"))
        ax.tick_params(
            axis="y",
            labelsize=max(self.font_ejes - 2, 9),
            pad=1,
        )
        ax.spines["left"].set_position(("outward", 6))
        ax.set_ylabel("Precio bid", fontsize=self.font_ejes)
        ax.set_title(
            "Árbol de precios y EQd", fontsize=19, fontweight="bold",
        )
        ax.grid(axis="y", linestyle=":", linewidth=0.7, alpha=0.45)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(
            handles=[
                Line2D([0], [0], color=self.COLOR_SUBIDA, lw=2, label="Sube"),
                Line2D(
                    [0], [0], color=self.COLOR_BAJADA,
                    linestyle="--", lw=2, label="Baja",
                ),
            ],
            loc="upper left", fontsize=12,
        )

    @staticmethod
    def _extraer_posiciones(nodos):
        # Una misma posicion conserva su id al cerrarse parcialmente.
        posiciones = {}
        for nodo in nodos:
            for op in nodo.operaciones:
                if not (
                    DibujadorTrips._es_apertura(op)
                    or DibujadorTrips._es_cierre(op)
                ):
                    continue
                nombre = str(op.posicion)
                if nombre not in posiciones:
                    posiciones[nombre] = {
                        "lado": DibujadorTrips._lado(op),
                        "apertura": None,
                        "cierres": [],
                    }
                if DibujadorTrips._es_apertura(op):
                    posiciones[nombre]["apertura"] = (nodo, op)
                else:
                    posiciones[nombre]["cierres"].append((nodo, op))
        return posiciones

    def _dibujar_posiciones(
        self, ax, nodos, ultimo_instante: int, es_camino: bool,
    ) -> None:
        posiciones = self._extraer_posiciones(nodos)
        if not posiciones:
            ax.text(
                0.5, 0.5, "Sin operaciones",
                transform=ax.transAxes, ha="center", va="center",
                fontsize=self.font_posicion,
            )
            ax.set_yticks([])
            return

        def clave_orden(nombre):
            entrada = posiciones[nombre]["apertura"]
            return (
                0 if entrada is None else 1,
                -1 if entrada is None else entrada[0].instante,
                nombre,
            )

        nombres = sorted(posiciones, key=clave_orden)

        # Separación visual solicitada:
        # - Primero todas las posiciones "pasadas/anterior".
        # - Después (con una fila de margen) las posiciones abiertas durante
        #   el horizonte k=0,1,2,...
        nombres_pasadas = [
            nombre for nombre in nombres
            if posiciones[nombre]["apertura"] is None
        ]
        nombres_horizonte = [
            nombre for nombre in nombres
            if posiciones[nombre]["apertura"] is not None
        ]

        hay_bloque_pasadas = len(nombres_pasadas) > 0
        hueco_separacion = 1 if hay_bloque_pasadas and nombres_horizonte else 0

        filas_por_nombre = {}
        for fila, nombre in enumerate(nombres_pasadas):
            filas_por_nombre[nombre] = fila

        base_horizonte = len(nombres_pasadas) + hueco_separacion
        for offset, nombre in enumerate(nombres_horizonte):
            filas_por_nombre[nombre] = base_horizonte + offset

        for nombre in nombres:
            fila = filas_por_nombre[nombre]
            info = posiciones[nombre]
            lado = info["lado"]
            color = self._color_lado(lado)
            apertura = info["apertura"]
            cierres = sorted(
                info["cierres"], key=lambda t: (t[0].instante, t[0].id),
            )

            pasada = apertura is None
            x_inicio = -0.35 if pasada else float(apertura[0].instante)
            lotes_abiertos = None if pasada else float(apertura[1].lotes)
            lotes_cerrados = sum(float(op.lotes) for _, op in cierres)

            # En el arbol completo los cierres de ramas alternativas NO se suman.
            # La linea de vida punteada solo representa posibilidades.
            if (
                es_camino
                and lotes_abiertos is not None
                and lotes_cerrados >= lotes_abiertos - 1e-8
                and cierres
            ):
                x_fin = float(max(n.instante for n, _ in cierres))
            else:
                x_fin = float(ultimo_instante)

            ax.plot(
                [x_inicio, x_fin], [fila, fila],
                color=color, lw=3.0,
                linestyle="-" if es_camino else ":",
                zorder=2,
            )
            ax.scatter(
                [x_inicio], [fila], s=95,
                color=color, edgecolors="white", linewidths=1, zorder=4,
            )

            letra = "C" if lado == "buy" else "V"
            if pasada:
                texto_apertura = f"{letra} {nombre} (anterior)"
            else:
                nodo_ap, op_ap = apertura
                texto_apertura = (
                    f"{letra} {float(op_ap.lotes):.2f} lotes "
                    f"@ {op_ap.precio}  [{nodo_ap.id}]"
                )

            ax.annotate(
                texto_apertura,
                xy=(x_inicio, fila), xytext=(3, 17),
                textcoords="offset points", ha="left", va="bottom",
                fontsize=self.font_posicion, color=color,
                fontweight="bold", zorder=5,
            )

            cierres_por_k = defaultdict(list)
            for nodo_c, op_c in cierres:
                cierres_por_k[nodo_c.instante].append((nodo_c, op_c))

            for instante, eventos in cierres_por_k.items():
                x = float(instante)
                ax.plot(
                    [x, x], [fila - 0.13, fila + 0.13],
                    color=self.COLOR_CIERRE, linewidth=2.1, zorder=5,
                )
                for i, (nodo_c, op_c) in enumerate(eventos):
                    etiqueta = (
                        f"-{float(op_c.lotes):.2f} "
                        f"@ {op_c.precio} [{nodo_c.id}]"
                    )
                    ax.annotate(
                        etiqueta,
                        xy=(x, fila), xytext=(0, -16 - i * 24),
                        textcoords="offset points", ha="center", va="top",
                        fontsize=self.font_cierre,
                        color=self.COLOR_CIERRE, fontweight="bold", zorder=5,
                    )

            # Las hojas NO fuerzan liquidacion: mostrar continuacion de inventario.
            if (
                es_camino
                and lotes_abiertos is not None
                and lotes_cerrados < lotes_abiertos - 1e-8
            ):
                restante = max(lotes_abiertos - lotes_cerrados, 0.0)
                ax.annotate(
                    f"{restante:.2f} abierto →",
                    xy=(ultimo_instante, fila),
                    xytext=(25, 0), textcoords="offset points",
                    fontsize=self.font_cierre, color=color,
                    fontweight="bold", va="center",
                    arrowprops=dict(arrowstyle="->", color=color, lw=2.0),
                    annotation_clip=False,
                )

        ax.set_xlim(-0.65, ultimo_instante + 0.7)
        max_fila = max(filas_por_nombre.values()) if filas_por_nombre else 0
        ax.set_ylim(-0.8, max_fila + 0.6)
        # Orden vertical solicitado: primero arriba las posiciones abiertas en
        # instantes tempranos (k=0, k=1, ...), quedando las más tardías debajo.
        ax.invert_yaxis()
        ax.set_yticks([])
        ax.set_xticks(range(ultimo_instante + 1))
        ax.set_xticklabels(
            [f"k={k}" for k in range(ultimo_instante + 1)],
            fontsize=self.font_ejes,
        )
        ax.set_xlabel("Instante temporal", fontsize=self.font_ejes)
        ax.grid(axis="x", linestyle=":", linewidth=0.7, alpha=0.5)
        ax.spines[["left", "right", "top", "bottom"]].set_visible(False)
        ax.legend(
            handles=[
                Patch(color=self.COLOR_COMPRA, label="Compra"),
                Patch(color=self.COLOR_VENTA, label="Venta"),
            ],
            loc="upper right", fontsize=12,
        )

    def draw(
        self,
        resultado,
        titulo: str = "TripsSolver — Árbol y operaciones",
        mostrar: bool = True,
        camino: Optional[list[str]] = None,
    ) -> Figure:
        """Construye una figura y opcionalmente la muestra. No guarda archivos."""
        nodos = self._nodos_visibles(resultado, camino)
        if not nodos:
            raise ValueError("No hay nodos que dibujar")

        ultimo_instante = max(n.instante for n in nodos)
        es_camino = camino is not None
        posiciones = self._extraer_posiciones(nodos)
        # Cálculo sobre nodos visuales colapsados para evitar sobre-dimensionar el lienzo
        grupos_visuales = self._nodos_colapsados(nodos)
        max_nodos_por_instante = max(
            sum(clave[0] == k for clave in grupos_visuales)
            for k in {n.instante for n in nodos}
        )

        # Fuente grande constante: aumentar lienzo en lugar de empequeñecer texto.
        ancho = max(19, (ultimo_instante + 1) * 5)
        alto_precios = max(12, max_nodos_por_instante * (2.8 if not es_camino else 1.2))
        alto_posiciones = max(5, len(posiciones) * 1.05 + 2)

        fig, (ax_precios, ax_posiciones) = plt.subplots(
            nrows=2,
            figsize=(ancho, alto_precios + alto_posiciones),
            gridspec_kw={
                "height_ratios": [alto_precios * 1.20, alto_posiciones * 0.85]
            },
            sharex=True,
        )
        fig.suptitle(
            titulo,
            fontsize=11,
            fontweight="bold",
            y=0.995,
        )

        self._dibujar_precios(ax_precios, resultado, nodos, es_camino)
        self._dibujar_posiciones(
            ax_posiciones, nodos, ultimo_instante, es_camino,
        )
        fig.subplots_adjust(
            left=0.045, right=0.97, top=0.965, bottom=0.05, hspace=0.07,
        )

        # GUARDADO DESACTIVADO POR PETICION DEL USUARIO:
        # fig.savefig("trips.png", dpi=200, bbox_inches="tight")
        # Si alguna vez quieres guardarlo, usa el icono "Guardar" de Matplotlib.
        if mostrar:
            plt.show(block=True)
        return fig

    def dibujar_arbol(self, resultado, mostrar: bool = True) -> Figure:
        return self.draw(
            resultado,
            titulo="",
            #titulo="TripsSolver — Árbol completo",
            mostrar=mostrar,
        )

    def dibujar_camino(
        self, resultado, indice: int, mostrar: bool = True,
    ) -> Figure:
        if not 0 <= indice < len(resultado.caminos):
            raise IndexError(f"El camino {indice} no existe")
        return self.draw(
            resultado,
            camino=resultado.caminos[indice],
            titulo=(
                f"TripsSolver — Camino {indice + 1}/"
                f"{len(resultado.caminos)}"
            ),
            mostrar=mostrar,
        )

    def dibujar_todo(self, resultado, mostrar: bool = True) -> list[Figure]:
        """Árbol completo + un gráfico por camino. Sin guardar en disco."""
        figuras = [self.dibujar_arbol(resultado, mostrar=False)]
        figuras.extend(
            self.dibujar_camino(resultado, i, mostrar=False)
            for i in range(len(resultado.caminos))
        )
        if mostrar:
            plt.show(block=True)
        return figuras
