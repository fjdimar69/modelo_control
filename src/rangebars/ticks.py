"""Fuentes de ticks (CSV ``time;bid;ask;volume`` de MetaTrader).

Todas producen ``TickBatch``: arrays columnares con la hora en ns (int64) y
bid/ask en pips enteros (int64). El volumen del CSV se ignora: en Forex
MetaTrader exporta 0 (solo hay volumen real en instrumentos de mercado
organizado); el "volumen" de las range bars será el número de ticks, igual
que el tick volume de las velas de MetaTrader.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Protocol

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from numba import njit

from .csvblocks import iter_csv_blocks

TICK_TIME_LEN = 23  # "2026.01.02 00:30:22.943"
AUTO_STREAM_BYTES = 1 << 30    # CSV de más de 1 GB -> lectura por bloques
DEFAULT_BLOCK_BYTES = 64 << 20  # tamaño de bloque por defecto (64 MB)


@dataclass(frozen=True, slots=True)
class TickBatch:
    """Bloque de ticks en orden temporal. Hora en ns; bid/ask en pips."""

    time: np.ndarray
    bid: np.ndarray
    ask: np.ndarray

    def __len__(self) -> int:
        return len(self.time)

    @classmethod
    def from_prices(cls, time, bid, ask, digits: int) -> "TickBatch":
        scale = 10 ** digits
        t = np.asarray(time)
        if np.issubdtype(t.dtype, np.datetime64):
            t = t.astype("datetime64[ns]").view(np.int64)
        return cls(np.ascontiguousarray(t, dtype=np.int64),
                   np.rint(np.asarray(bid, np.float64) * scale).astype(np.int64),
                   np.rint(np.asarray(ask, np.float64) * scale).astype(np.int64))

    def slice(self, a: int, b: int) -> "TickBatch":
        return TickBatch(self.time[a:b], self.bid[a:b], self.ask[a:b])


class TickSource(Protocol):
    def iter_batches(self) -> Iterator[TickBatch]: ...


# ----------------------------------------------------------------- parseo de horas

@njit(cache=True, nogil=True)
def _days_from_civil(y, m, d):
    """Días desde 1970-01-01 (algoritmo de H. Hinnant, calendario gregoriano)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    mp = m - 3 if m > 2 else m + 9
    doy = (153 * mp + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


@njit(cache=True, nogil=True)
def _parse_bytes(raw, n, out):
    """Parsea n horas 'YYYY.MM.DD HH:MM:SS.mmm' contiguas en ``raw`` (uint8).
    Devuelve False si alguna no cumple el formato exacto."""
    L = 23
    v = np.zeros(7, np.int64)
    spans = ((0, 4), (5, 7), (8, 10), (11, 13), (14, 16), (17, 19), (20, 23))
    for i in range(n):
        base = i * L
        if (raw[base + 4] != 46 or raw[base + 7] != 46 or raw[base + 10] != 32
                or raw[base + 13] != 58 or raw[base + 16] != 58 or raw[base + 19] != 46):
            return False
        for k in range(7):
            a, z = spans[k]
            acc = 0
            for j in range(a, z):
                c = raw[base + j] - 48
                if c < 0 or c > 9:
                    return False
                acc = acc * 10 + c
            v[k] = acc
        if v[1] < 1 or v[1] > 12 or v[2] < 1 or v[2] > 31:
            return False
        days = _days_from_civil(v[0], v[1], v[2])
        ms = ((v[3] * 60 + v[4]) * 60 + v[5]) * 1000 + v[6]
        out[i] = days * 86_400_000_000_000 + ms * 1_000_000
    return True


def _parse_fixed_width(arr: pa.Array) -> np.ndarray | None:
    """Camino rápido para 'YYYY.MM.DD HH:MM:SS.mmm' (todas de 23 caracteres).

    Lee directamente el buffer de bytes de Arrow con un bucle Numba (sin
    copias intermedias). Devuelve None si alguna fila no tiene ese formato
    exacto; entonces se usa el camino general.
    """
    n = len(arr)
    if n == 0:
        return np.empty(0, np.int64)
    if arr.null_count or not pa.types.is_string(arr.type):
        return None
    offsets = np.frombuffer(arr.buffers()[1], dtype=np.int32)[arr.offset: arr.offset + n + 1]
    if offsets[-1] - offsets[0] != n * TICK_TIME_LEN or \
            not (np.diff(offsets) == TICK_TIME_LEN).all():
        return None
    raw = np.frombuffer(arr.buffers()[2], dtype=np.uint8)[offsets[0]:offsets[-1]]
    out = np.empty(n, np.int64)
    return out if _parse_bytes(raw, n, out) else None


def parse_tick_times(col: pa.Array | pa.ChunkedArray) -> np.ndarray:
    """Columna de texto 'YYYY.MM.DD HH:MM:SS[.fff]' -> int64 ns.

    Una ChunkedArray se procesa trozo a trozo: unir los trozos de una columna
    de texto de más de 2 GB desborda los offsets de 32 bits de Arrow.
    """
    if isinstance(col, pa.ChunkedArray):
        if col.num_chunks == 0:
            return np.empty(0, np.int64)
        return np.concatenate([parse_tick_times(c) for c in col.chunks])
    fast = _parse_fixed_width(col)
    if fast is not None:
        return fast
    iso = pc.replace_substring_regex(col, pattern=r"^(\d{4})\.(\d{2})\.(\d{2})",
                                     replacement=r"\1-\2-\3")
    return iso.cast(pa.timestamp("ns")).to_numpy(zero_copy_only=False).view(np.int64)


# ----------------------------------------------------------------- fuentes

def _record_to_batch(table: pa.Table | pa.RecordBatch, digits: int) -> TickBatch:
    scale = 10 ** digits

    def pips(name: str) -> np.ndarray:
        x = table.column(name).to_numpy(zero_copy_only=False)
        return np.rint(x * scale).astype(np.int64)

    time = table.column("time")
    if pa.types.is_timestamp(time.type):  # Parquet ya guardado con tipo fecha
        t = time.cast(pa.timestamp("ns")).to_numpy(zero_copy_only=False).view(np.int64)
    else:
        t = parse_tick_times(time)
    return TickBatch(np.ascontiguousarray(t), pips("bid"), pips("ask"))


def _tick_csv_options(block_size: int | None):
    read = pacsv.ReadOptions(use_threads=True, block_size=block_size)
    parse = pacsv.ParseOptions(delimiter=";")
    convert = pacsv.ConvertOptions(
        column_types={"time": pa.string(), "bid": pa.float64(), "ask": pa.float64()},
        include_columns=["time", "bid", "ask"],
    )
    return read, parse, convert


@dataclass(frozen=True, slots=True)
class CsvTickSource:
    """CSV de ticks.

    ``block_size=None``: automático. Ficheros de hasta ``AUTO_STREAM_BYTES``
    (1 GB) se leen de una vez (más rápido); los mayores, en streaming por
    bloques de 64 MB con memoria acotada. ``block_size=N`` fuerza bloques de N bytes.
    """

    path: str | Path
    digits: int
    block_size: int | None = None

    def iter_batches(self) -> Iterator[TickBatch]:
        block = self.block_size
        if block is None and Path(self.path).stat().st_size > AUTO_STREAM_BYTES:
            block = DEFAULT_BLOCK_BYTES
        read, parse, convert = _tick_csv_options(block)
        if block is None:
            yield _record_to_batch(pacsv.read_csv(self.path, read, parse, convert), self.digits)
            return
        for table in iter_csv_blocks(self.path, block, parse, convert):
            yield _record_to_batch(table, self.digits)


@dataclass(frozen=True, slots=True)
class ParquetTickSource:
    path: str | Path
    digits: int
    batch_rows: int | None = None

    def iter_batches(self) -> Iterator[TickBatch]:
        if self.batch_rows is None:
            yield _record_to_batch(pq.read_table(self.path), self.digits)
            return
        for rb in pq.ParquetFile(self.path).iter_batches(batch_size=self.batch_rows):
            yield _record_to_batch(rb, self.digits)


@dataclass(frozen=True, slots=True)
class MemoryTickSource:
    batches: tuple[TickBatch, ...]

    def iter_batches(self) -> Iterator[TickBatch]:
        yield from self.batches


def ticks_csv_to_parquet(csv_path: str | Path, parquet_path: str | Path,
                         block_size: int = 64 << 20) -> None:
    """Convierte el CSV de ticks a Parquet (hora ya parseada) por bloques."""
    _, parse, convert = _tick_csv_options(block_size)
    schema = pa.schema([("time", pa.timestamp("ns")), ("bid", pa.float64()),
                        ("ask", pa.float64())])
    with pq.ParquetWriter(parquet_path, schema, compression="zstd") as writer:
        for tb in iter_csv_blocks(csv_path, block_size, parse, convert):
            t = pa.array(parse_tick_times(tb.column("time")).view("datetime64[ns]"))
            writer.write_table(pa.table({"time": t, "bid": tb.column("bid"),
                                         "ask": tb.column("ask")}, schema=schema))
