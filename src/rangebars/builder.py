"""Constructor de range bars con estado (bloque a bloque)."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import kernel as K
from .candles import CandleBatch
from .config import RangeBarConfig

_NS = 1_000_000_000


@dataclass(frozen=True, slots=True)
class RangeBarBatch:
    """Bloque de range bars en formato columnar. Precios en pips (int64)."""

    time: np.ndarray      # int64 ns, hora de apertura
    open: np.ndarray      # int64 pips
    close: np.ndarray     # int64 pips
    volume: np.ndarray    # float64
    gap: np.ndarray       # bool
    complete: np.ndarray  # bool
    # columnas adicionales propias de la fuente (p. ej. spread y synthetic en ticks)
    extra: dict[str, np.ndarray] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.time)

    @staticmethod
    def empty(extra: dict[str, np.dtype] | None = None) -> "RangeBarBatch":
        i = np.empty(0, np.int64)
        b = np.empty(0, np.bool_)
        ex = {k: np.empty(0, dt) for k, dt in (extra or {}).items()}
        return RangeBarBatch(i, i, i, np.empty(0, np.float64), b, b, ex)


def validate_batch(batch: CandleBatch, prev_time: int | None) -> None:
    """Comprobaciones vectorizadas (coste despreciable frente a la lectura)."""
    o, h, l, c = batch.open, batch.high, batch.low, batch.close
    bad = (h < np.maximum(o, c)) | (l > np.minimum(o, c))
    if bad.any():
        i = int(np.argmax(bad))
        raise ValueError(f"Vela {i} del bloque con OHLC incoherente: "
                         f"o={o[i]} h={h[i]} l={l[i]} c={c[i]}")
    t = batch.time
    if len(t) and prev_time is not None and t[0] <= prev_time:
        raise ValueError("El bloque no continúa en orden temporal al anterior")
    if len(t) > 1 and not (np.diff(t) > 0).all():
        i = int(np.argmax(np.diff(t) <= 0)) + 1
        raise ValueError(f"Velas no ordenadas de antigua a reciente (posición {i})")


class RangeBarBuilder:
    """Convierte bloques de velas en range bars conservando el estado.

    ``feed`` devuelve las barras completadas en el bloque; la barra en curso
    está siempre disponible en ``current_bar()``. Procesar el CSV entero o en
    N bloques da exactamente el mismo resultado.
    """

    def __init__(self, config: RangeBarConfig, validate: bool = True) -> None:
        self.config = config
        self.validate = validate
        self._si, self._sf = K.new_state()

    def feed(self, batch: CandleBatch) -> RangeBarBatch:
        if len(batch) == 0:
            return RangeBarBatch.empty()
        si = self._si
        if self.validate:
            validate_batch(batch, int(si[K.PREV_T]) if si[K.HAS_PREV] else None)
        R = self.config.r_pips
        bound = int(K.path_length(batch.open, batch.high, batch.low, batch.close,
                                  si[K.PREV_CLOSE], si[K.HAS_PREV])) // R + 2
        out_t = np.empty(bound, np.int64)
        out_o = np.empty(bound, np.int64)
        out_c = np.empty(bound, np.int64)
        out_v = np.empty(bound, np.float64)
        out_g = np.empty(bound, np.int64)
        n = K.build_range_bars(
            batch.time, batch.open, batch.high, batch.low, batch.close, batch.volume,
            np.int64(R), np.int64(self.config.candle_duration_s * _NS),
            np.int64(self.config.gap_threshold_s * _NS),
            si, self._sf, out_t, out_o, out_c, out_v, out_g,
        )
        return RangeBarBatch(out_t[:n], out_o[:n], out_c[:n], out_v[:n],
                             out_g[:n].astype(np.bool_), np.ones(n, np.bool_))

    def current_bar(self) -> RangeBarBatch:
        """Barra en curso: abre en el último nivel tocado y su close es el
        precio actual (cierre de la vela más reciente). complete=False."""
        si = self._si
        if not si[K.ANCHORED]:
            return RangeBarBatch.empty()
        return RangeBarBatch(
            np.array([si[K.BAR_T]], np.int64),
            np.array([si[K.LEVEL]], np.int64),
            np.array([si[K.PREV_CLOSE]], np.int64),
            np.array([self._sf[K.BAR_VOL]], np.float64),
            np.array([bool(si[K.BAR_GAP])]),
            np.array([False]),
        )

    @property
    def current_price(self) -> int | None:
        return int(self._si[K.PREV_CLOSE]) if self._si[K.HAS_PREV] else None


# ============================================================== ticks

from . import tick_kernel as TK  # noqa: E402
from .config import PriceSide  # noqa: E402
from .ticks import TickBatch  # noqa: E402

TICK_EXTRA = {"spread_mean_pips": np.dtype(np.float64),
              "spread_max_pips": np.dtype(np.float64),
              "synthetic": np.dtype(np.bool_),
              **{name: np.dtype(np.float64) for name in TK.FEATURES}}


def validate_ticks(batch: TickBatch, prev_time: int | None) -> None:
    t = batch.time
    if len(t) and prev_time is not None and t[0] < prev_time:
        raise ValueError("El bloque de ticks no continúa en orden temporal al anterior")
    if len(t) > 1:
        bad = np.diff(t) < 0
        if bad.any():
            raise ValueError(f"Ticks no ordenados en el tiempo (posición {int(np.argmax(bad)) + 1})")


class TickRangeBarBuilder:
    """Range bars a partir de ticks. Misma interfaz que ``RangeBarBuilder``:
    ``feed(batch) -> RangeBarBatch`` y ``current_bar()``.

    Columnas extra: spread_mean_pips, spread_max_pips, synthetic (barra
    abierta por un salto de precio, sin ningún tick en su nivel de apertura) y
    las medidas intrabarra de ``tick_kernel.FEATURES`` (NaN en barras synthetic
    y en la barra en curso). Spreads en pips (10**-digits).
    ``volume`` es el número de ticks de la barra (ver ``n_price_ticks``).
    """

    def __init__(self, config: RangeBarConfig, price: PriceSide | str = PriceSide.BID,
                 validate: bool = True, n_price_ticks: bool = True) -> None:
        """``n_price_ticks=True`` (por defecto): volume cuenta solo los ticks en
        los que cambia el precio usado. False: cuenta todos los ticks."""
        self.config = config
        self.n_price_ticks = n_price_ticks
        self.price = PriceSide(price)
        self.validate = validate
        self._k = 2 if self.price is PriceSide.MID else 1  # mid en medios pips
        self._R = config.r_pips * self._k
        self._st = TK.new_state()
        self._buf = np.empty(1024, np.int64)  # horas de los ticks de la barra en curso

    def _work_price(self, batch: TickBatch) -> np.ndarray:
        if self.price is PriceSide.BID:
            return batch.bid
        if self.price is PriceSide.ASK:
            return batch.ask
        return batch.bid + batch.ask

    def feed(self, batch: TickBatch) -> RangeBarBatch:
        if len(batch) == 0:
            return RangeBarBatch.empty(TICK_EXTRA)
        st = self._st
        if self.validate:
            validate_ticks(batch, int(st[TK.PREV_T]) if st[TK.HAS_PREV] else None)
        p = np.ascontiguousarray(self._work_price(batch))
        spread = np.ascontiguousarray(batch.ask - batch.bid)
        bound = int(TK.max_bars(p, st[TK.PREV_P], st[TK.HAS_PREV], np.int64(self._R)))
        o_t = np.empty(bound, np.int64)
        o_o = np.empty(bound, np.int64)
        o_c = np.empty(bound, np.int64)
        o_n = np.empty(bound, np.int64)
        o_v = np.empty(bound, np.int64)
        o_g = np.empty(bound, np.int64)
        o_s = np.empty(bound, np.int64)
        o_ss = np.empty(bound, np.int64)
        o_sm = np.empty(bound, np.int64)
        o_f = np.empty((bound, TK.N_FEAT), np.float64)
        need = int(st[TK.BAR_V]) + len(batch)  # peor caso: todo el bloque en una barra
        if len(self._buf) < need:
            grown = np.empty(max(need, 2 * len(self._buf)), np.int64)
            grown[:st[TK.BAR_V]] = self._buf[:st[TK.BAR_V]]
            self._buf = grown
        n = TK.build_tick_range_bars(
            batch.time, p, spread, np.int64(self._R),
            np.int64(self.config.gap_threshold_s * _NS), np.int64(self.n_price_ticks), st,
            o_t, o_o, o_c, o_n, o_v, o_g, o_s, o_ss, o_sm, o_f, self._buf)
        cnt = o_n[:n]
        return RangeBarBatch(
            o_t[:n], o_o[:n] // self._k, o_c[:n] // self._k, o_v[:n].astype(np.float64),
            o_g[:n].astype(np.bool_), np.ones(n, np.bool_),
            {"spread_mean_pips": o_ss[:n] / np.maximum(cnt, 1),
             "spread_max_pips": o_sm[:n].astype(np.float64),
             "synthetic": o_s[:n].astype(np.bool_),
             **{name: o_f[:n, j].copy() for j, name in enumerate(TK.FEATURES)}})

    def current_bar(self) -> RangeBarBatch:
        """Barra en curso: open = último nivel tocado, close = precio del último tick."""
        st = self._st
        if not st[TK.ANCHORED]:
            return RangeBarBatch.empty(TICK_EXTRA)
        n = int(st[TK.BAR_N])
        k = self._k
        close = st[TK.PREV_P] / k  # con mid puede ser medio pip
        return RangeBarBatch(
            np.array([st[TK.BAR_T]], np.int64),
            np.array([st[TK.LEVEL] // k], np.int64),
            np.array([close], np.float64),
            np.array([float(st[TK.BAR_V])]),
            np.array([bool(st[TK.BAR_GAP])]),
            np.array([False]),
            {"spread_mean_pips": np.array([st[TK.BAR_SPREAD_SUM] / max(n, 1)]),
             "spread_max_pips": np.array([float(st[TK.BAR_SPREAD_MAX])]),
             "synthetic": np.array([bool(st[TK.BAR_SYNTH])]),
             **{name: np.array([np.nan]) for name in TK.FEATURES}})
