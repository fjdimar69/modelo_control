from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Optional, Tuple

from common.price import Price


# ──────────────────────────────────────────────────────────────────────────────
# Entrada: ProblemaSolver
# ──────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ProblemaSolver:
    """
    Value Object que encapsula todos los datos de entrada de DifferencesSolver.

    Attributes
    ----------
    precio_inicial    : Price en k=0.
    precios_acierto   : Tupla de Price de acierto para k=1..N.
    precios_fallo     : Tupla de Price de fallo   para k=1..N.
    trayectoria_acierto, trayectoria_fallo: Datos originales para k=1..N,
                        o None si no se proporcionaron. Cero no es ausencia.
    uso_trayectorias   : Declaración de la estrategia para cada rama ('a'/'f'):
                        suelo, ignorada o desconocido. None conserva la
                        compatibilidad con productores sin estos metadatos.
    posiciones_pasadas: Posiciones abiertas antes de k=0.
    """
    precio_inicial: Price
    precios_acierto: Tuple[Price, ...]
    precios_fallo: Tuple[Price, ...]
    trayectoria_acierto: Optional[Tuple[float, ...]]
    trayectoria_fallo: Optional[Tuple[float, ...]]
    posiciones_pasadas: Tuple
    uso_trayectorias: Optional[Dict[str, str]] = None

    @property
    def n(self) -> int:
        return len(self.precios_acierto)

    def precio_acierto(self, k: int) -> Price:
        return self.precios_acierto[k - 1]

    def precio_fallo(self, k: int) -> Price:
        return self.precios_fallo[k - 1]


# ──────────────────────────────────────────────────────────────────────────────
# Salida: ResultadoSolver y sus Value Objects
# ──────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class MagnitudesEscenario:
    """
    Value Object con las magnitudes LP de un escenario (k, s).

    Attributes
    ----------
    pl : Profit/Loss flotante neto en (k,s).
    bn : Beneficio neto realizado exactamente en (k,s).
    eq : Equity total = PL + Σ BN acumulados en la ruta desde k=0.
    eq_close : Equity "on close" — valor que se obtendría si se cerraran
               todas las posiciones previas al propio nodo (excluye aperturas
               nuevas en k). Puede ser None si no se computó.
    eq_sin_redondear: EQ resuelta antes del redondeo del DTO. Se utiliza para
               comparaciones visuales, sin cambiar eq ni su contrato existente.
               None significa que no hay precisión suficiente acreditada.
    """
    pl: float
    bn: float
    eq: float
    eq_close: Optional[float] = None
    eq_sin_redondear: Optional[float] = None


@dataclass(frozen=True)
class CierreResultado:
    """
    Value Object que describe el cierre (parcial o total) de una posición.

    Attributes
    ----------
    instante      : Instante k. 0 para cierres en P0.
    escenario     : 'a' (acierto), 'f' (fallo) o None (k=0, sin bifurcación).
    precio_cierre : Precio al que se cierra.
    lotes         : Lotes cerrados.
    """
    instante: int
    escenario: Optional[str]
    precio_cierre: Decimal
    lotes: float


@dataclass(frozen=True)
class PosicionResultado:
    """
    DTO que describe una posición abierta y todos sus cierres.

    Attributes
    ----------
    tipo               : 'compra' o 'venta'.
    instante_apertura  : Instante k de apertura. -1 para posiciones pasadas.
    escenario_apertura : 'a', 'f' o None (para k=0 y pasadas).
    precio_apertura    : Precio de apertura.
    lotes_apertura     : Lotes abiertos.
    cierres            : Tupla de CierreResultado con lotes > 0.
    """
    tipo: str
    instante_apertura: int
    escenario_apertura: Optional[str]
    precio_apertura: Decimal
    lotes_apertura: float
    cierres: Tuple[CierreResultado, ...]


@dataclass(frozen=True)
class ResultadoSolver:
    """
    DTO raíz que encapsula toda la salida de DifferencesSolver.solve().

    Attributes
    ----------
    objetivo   : Valor óptimo de la función objetivo de la estrategia.
                 · EstrategiaMaximinFallo     → riesgo maximin sobre EQ(k,'f').
                 · EstrategiaMaximizarAcierto → suma ponderada Σ (N-k+1)·EQ(k,'a').
    pl0        : Profit/Loss flotante en k=0 (tras cierres en k=0).
    bn0        : Beneficio neto realizado en k=0 (cierres de posiciones pasadas).
    eq0        : Equity en k=0 = BN0 + PL0.
    magnitudes : (k, s) → MagnitudesEscenario, k=1..N, s='a'/'f'.
                 Ahora MagnitudesEscenario incluye `eq_close` como magnitud adicional.
    posiciones : Todas las posiciones con sus cierres.
    """
    objetivo: float
    pl0: float
    bn0: float
    eq0: float
    magnitudes: Dict[Tuple[int, str], MagnitudesEscenario]
    posiciones: Tuple[PosicionResultado, ...]

    @property
    def riesgo(self) -> float:
        """Alias de objetivo. Compatible con EstrategiaMaximinFallo."""
        return self.objetivo

    def eq(self, k: int, s: str) -> float:
        return self.magnitudes[(k, s)].eq

    def bn(self, k: int, s: str) -> float:
        return self.magnitudes[(k, s)].bn

    def pl(self, k: int, s: str) -> float:
        return self.magnitudes[(k, s)].pl

    def eq_on_close(self, k: int, s: str) -> Optional[float]:
        """
        Devuelve el EquityOnClose para el nodo (k,s) si fue calculado, o None.
        Es equivalente a solicitar la magnitud `eq_close` del escenario.
        """
        mag = self.magnitudes.get((k, s))
        return None if mag is None else mag.eq_close

    def imprimir_operaciones(self, titulo: str = "OPERACIONES DifferencesSolver") -> None:
        print()
        print("=" * 90)
        print(f"  {titulo}")
        print("=" * 90)

        if not self.posiciones:
            print("  (sin posiciones)")
            print("=" * 90)
            return

        for i, p in enumerate(self.posiciones, start=1):
            esc_ap = p.escenario_apertura if p.escenario_apertura is not None else "-"
            print(
                f"[{i:03d}] tipo={p.tipo:<6} "
                f"apertura(k={p.instante_apertura:>2}, esc={esc_ap}, "
                f"precio={float(p.precio_apertura):.5f}, lotes={p.lotes_apertura:.5f})"
            )

            if not p.cierres:
                print("      cierres: (sin cierres)")
                continue

            cierres_ordenados = sorted(
                p.cierres,
                key=lambda c: (c.instante, "" if c.escenario is None else c.escenario),
            )

            for c in cierres_ordenados:
                esc_c = c.escenario if c.escenario is not None else "-"
                print(
                    f"      -> cierre(k={c.instante:>2}, esc={esc_c}, "
                    f"precio={float(c.precio_cierre):.5f}, lotes={c.lotes:.5f})"
                )

        print("=" * 90)
        print()
