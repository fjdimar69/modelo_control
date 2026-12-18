"""Orquestación: fuente (velas o ticks) -> builder -> DataFrame / CSV de range bars."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator, Protocol

import numpy as np
import pandas as pd

from .builder import RangeBarBatch, RangeBarBuilder, TickRangeBarBuilder
from .candles import CandleSource, CsvCandleSource, prefetch
from .config import PriceSide, RangeBarConfig
from .ticks import CsvTickSource, TickSource

COLUMNS = ("time", "open", "close", "volume", "gap", "complete")


class Builder(Protocol):
    """Contrato común de los constructores (velas y ticks)."""

    def feed(self, batch) -> RangeBarBatch: ...
    def current_bar(self) -> RangeBarBatch: ...


class Source(Protocol):
    def iter_batches(self) -> Iterator: ...


def to_dataframe(batches: Iterable[RangeBarBatch], digits: int) -> pd.DataFrame:
    """Une bloques en un DataFrame (de la barra más antigua a la más reciente).

    Columnas comunes: time (datetime64[ns], apertura), open, close (float64),
    volume (float64), gap (bool), complete (bool; False solo en la barra en curso).
    Después, las columnas extra de la fuente (ticks: spread_mean_pips,
    spread_max_pips, synthetic).
    """
    batches = list(batches)
    extra_names = list(batches[0].extra) if batches else []
    non_empty = [b for b in batches if len(b)] or batches[:1] or [RangeBarBatch.empty()]
    scale = float(10 ** digits)

    def cat(name: str) -> np.ndarray:
        return np.concatenate([getattr(b, name) for b in non_empty])

    data = {
        "time": cat("time").view("datetime64[ns]"),
        "open": cat("open") / scale,
        "close": cat("close") / scale,
        "volume": cat("volume"),
        "gap": cat("gap"),
        "complete": cat("complete"),
    }
    for name in extra_names:
        data[name] = np.concatenate([b.extra[name] for b in non_empty])
    return pd.DataFrame(data, columns=list(COLUMNS) + extra_names)


def run_builder(source: Source, builder: Builder, digits: int, *,
                use_prefetch: bool = True) -> pd.DataFrame:
    """Bucle genérico: sirve para cualquier fuente + builder compatibles.
    Incluye la barra en curso como última fila (complete=False)."""
    batches = source.iter_batches()
    if use_prefetch:
        batches = prefetch(batches)
    out = [builder.feed(b) for b in batches]
    out.append(builder.current_bar())
    return to_dataframe(out, digits)


def run(source: CandleSource, config: RangeBarConfig, *,
        use_prefetch: bool = True, validate: bool = True) -> pd.DataFrame:
    """Range bars desde VELAS."""
    return run_builder(source, RangeBarBuilder(config, validate=validate), config.digits,
                       use_prefetch=use_prefetch)


def run_ticks(source: TickSource, config: RangeBarConfig, *,
              price: PriceSide | str = PriceSide.BID, n_price_ticks: bool = True,
              use_prefetch: bool = True, validate: bool = True) -> pd.DataFrame:
    """Range bars desde TICKS. ``n_price_ticks``: ver ``TickRangeBarBuilder``."""
    return run_builder(source, TickRangeBarBuilder(config, price, validate, n_price_ticks),
                       config.digits,
                       use_prefetch=use_prefetch)


CSV_OUT_TIME_FORMAT = "%Y.%m.%d %H:%M:%S.%f"
INTEGER_COLUMNS = {"n_mid_crossings"}
FLOAT_DECIMALS = {"spread_mean_pips": 2, "spread_max_pips": 2, "spread_close": 2,
                  "spread_change": 2, "max_pause_s": 3}


def range_bars_to_csv(df: pd.DataFrame, path: str | Path, digits: int, *,
                      sep: str = ";", volume_decimals: int | None = None) -> None:
    """Escribe el DataFrame de range bars en CSV para otro proceso.

    - time con milisegundos ('2025.01.02 00:31:42.857').
    - open/close con ``digits`` decimales (la barra en curso con mid puede
      tener medio pip: se escribe con un decimal más).
    - volume sin decimales si todos son enteros (ticks); si no, 3 decimales.
    - columnas bool como 0/1; spreads con 2 decimales, resto de medidas con 4;
      NaN (barras synthetic y barra en curso) como campo vacío.
    """
    if volume_decimals is None:
        vol = df["volume"].to_numpy()
        volume_decimals = 0 if np.all(vol == np.round(vol)) else 3
    price_fmt = f"{{:.{digits}f}}".format
    out = {"time": df["time"].dt.strftime(CSV_OUT_TIME_FORMAT).str[:-3],
           "open": df["open"].map(price_fmt)}
    close_digits = digits
    if len(df) and not np.allclose(df["close"] * 10**digits, np.round(df["close"] * 10**digits)):
        close_digits = digits + 1
    out["close"] = df["close"].map(f"{{:.{close_digits}f}}".format)
    out["volume"] = df["volume"].map(f"{{:.{volume_decimals}f}}".format)
    for name in df.columns[4:]:
        col = df[name]
        if col.dtype == bool:
            out[name] = col.astype(np.int8)
        elif np.issubdtype(col.dtype, np.floating):
            vals = col.dropna().to_numpy()
            if name in INTEGER_COLUMNS or (len(vals) and np.all(vals == np.round(vals))
                                           and name not in FLOAT_DECIMALS):
                fmt = "{:.0f}".format
            else:
                fmt = f"{{:.{FLOAT_DECIMALS.get(name, 4)}f}}".format
            out[name] = [("" if v != v else fmt(v)) for v in col.to_numpy()]  # NaN -> vacío
        else:
            out[name] = col
    pd.DataFrame(out).to_csv(path, sep=sep, index=False, lineterminator="\n")


def range_bars_from_csv(path: str | Path, r_pips: int, digits: int, *,
                        candle_duration_s: int = 60, gap_threshold_s: int = 3600,
                        block_size: int | None = None) -> pd.DataFrame:
    """Atajo: CSV de VELAS -> DataFrame de range bars."""
    cfg = RangeBarConfig(r_pips, digits, candle_duration_s, gap_threshold_s)
    return run(CsvCandleSource(path, digits, block_size), cfg)


def range_bars_from_ticks_csv(path: str | Path, r_pips: int, digits: int, *,
                              price: PriceSide | str = PriceSide.BID,
                              n_price_ticks: bool = True,
                              gap_threshold_s: int = 3600,
                              block_size: int | None = None) -> pd.DataFrame:
    """Atajo: CSV de TICKS -> DataFrame de range bars.

    ``block_size`` en bytes para leer en streaming (recomendado con ficheros
    de varios GB, p. ej. 64 MB); None lee todo de una vez.
    """
    cfg = RangeBarConfig(r_pips, digits, gap_threshold_s=gap_threshold_s)
    return run_ticks(CsvTickSource(path, digits, block_size), cfg, price=price,
                     n_price_ticks=n_price_ticks)
