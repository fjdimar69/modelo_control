"""Fuentes de velas temporales.

Todas las fuentes producen ``CandleBatch``: un bloque de velas en formato
columnar (arrays de NumPy), con precios ya convertidos a pips enteros.
El resto del sistema no sabe de dónde vienen los datos (CSV, Parquet,
memoria o, en el futuro, un feed en tiempo real).
"""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Protocol

import numpy as np
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from .csvblocks import iter_csv_blocks

CSV_TIME_FORMAT = "%Y.%m.%d %H:%M"
PRICE_COLUMNS = ("open", "high", "low", "close")


@dataclass(frozen=True, slots=True)
class CandleBatch:
    """Bloque de velas ordenadas de la más antigua a la más reciente.

    ``time`` en nanosegundos desde epoch (int64); precios en pips (int64);
    ``volume`` en float64.
    """

    time: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray

    def __len__(self) -> int:
        return len(self.time)

    @classmethod
    def from_prices(cls, time, open_, high, low, close, volume, digits: int) -> "CandleBatch":
        """Crea un bloque a partir de precios decimales (float) y tiempos datetime64."""
        scale = 10 ** digits

        def to_pips(x) -> np.ndarray:
            return np.rint(np.asarray(x, dtype=np.float64) * scale).astype(np.int64)

        t = np.asarray(time)
        if np.issubdtype(t.dtype, np.datetime64):
            t = t.astype("datetime64[ns]").view(np.int64)
        return cls(
            time=np.ascontiguousarray(t, dtype=np.int64),
            open=to_pips(open_),
            high=to_pips(high),
            low=to_pips(low),
            close=to_pips(close),
            volume=np.ascontiguousarray(volume, dtype=np.float64),
        )


class CandleSource(Protocol):
    """Contrato de cualquier origen de velas."""

    def iter_batches(self) -> Iterator[CandleBatch]: ...


def _table_to_batch(table: pa.Table | pa.RecordBatch, digits: int) -> CandleBatch:
    def col(name: str) -> np.ndarray:
        return table.column(name).to_numpy(zero_copy_only=False)

    return CandleBatch.from_prices(
        col("time"), col("open"), col("high"), col("low"), col("close"), col("volume"), digits
    )


_SCHEMA = {
    "time": pa.timestamp("ns"),
    "open": pa.float64(),
    "high": pa.float64(),
    "low": pa.float64(),
    "close": pa.float64(),
    "volume": pa.float64(),
}


def _csv_options(block_size: int | None):
    read = pacsv.ReadOptions(use_threads=True, block_size=block_size)
    parse = pacsv.ParseOptions(delimiter=";")
    convert = pacsv.ConvertOptions(
        column_types=_SCHEMA,
        timestamp_parsers=[CSV_TIME_FORMAT],
        include_columns=list(_SCHEMA),
    )
    return read, parse, convert


@dataclass(frozen=True, slots=True)
class CsvCandleSource:
    """Lee el CSV ``time;open;high;low;close;volume`` con pyarrow.

    - ``block_size=None``: lectura completa multihilo (lo más rápido si cabe
      en memoria; 1M de filas ~ 50 MB).
    - ``block_size=N`` bytes: lectura en streaming por bloques, memoria acotada.
    """

    path: str | Path
    digits: int
    block_size: int | None = None

    def iter_batches(self) -> Iterator[CandleBatch]:
        read, parse, convert = _csv_options(self.block_size)
        if self.block_size is None:
            table = pacsv.read_csv(self.path, read, parse, convert)
            yield _table_to_batch(table, self.digits)
            return
        for table in iter_csv_blocks(self.path, self.block_size, parse, convert):
            yield _table_to_batch(table, self.digits)


@dataclass(frozen=True, slots=True)
class ParquetCandleSource:
    """Lee velas de un Parquet (caché del CSV, mucho más rápido de releer)."""

    path: str | Path
    digits: int
    batch_rows: int | None = None

    def iter_batches(self) -> Iterator[CandleBatch]:
        if self.batch_rows is None:
            yield _table_to_batch(pq.read_table(self.path), self.digits)
            return
        for rb in pq.ParquetFile(self.path).iter_batches(batch_size=self.batch_rows):
            yield _table_to_batch(rb, self.digits)


@dataclass(frozen=True, slots=True)
class MemoryCandleSource:
    """Fuente en memoria (tests, datos ya cargados)."""

    batches: tuple[CandleBatch, ...]

    def iter_batches(self) -> Iterator[CandleBatch]:
        yield from self.batches


def csv_to_parquet(csv_path: str | Path, parquet_path: str | Path) -> None:
    """Convierte el CSV a Parquet una sola vez (caché para ejecuciones futuras)."""
    read, parse, convert = _csv_options(None)
    table = pacsv.read_csv(csv_path, read, parse, convert)
    pq.write_table(table, parquet_path, compression="zstd")


def prefetch(it: Iterator[CandleBatch], depth: int = 2) -> Iterator[CandleBatch]:
    """Lee el bloque k+1 en un hilo mientras se procesa el bloque k.

    pyarrow y el kernel de Numba (nogil) liberan el GIL, así que lectura y
    cálculo se solapan de verdad.
    """
    q: queue.Queue = queue.Queue(maxsize=depth)
    done = object()

    def producer() -> None:
        try:
            for item in it:
                q.put(item)
        except BaseException as exc:  # se relanza en el consumidor
            q.put(exc)
        finally:
            q.put(done)

    threading.Thread(target=producer, daemon=True).start()
    while True:
        item = q.get()
        if item is done:
            return
        if isinstance(item, BaseException):
            raise item
        yield item
