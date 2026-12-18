"""Lectura de CSV grandes por bloques con memoria acotada.

``pyarrow.csv.open_csv`` lee el fichero por delante sin límite: con un CSV de
2,6 GB llega a ~3 GB de memoria aunque se procesen bloques de 64 MB. Aquí el
fichero se corta en bloques de bytes (siempre en un final de línea) y cada
bloque se analiza con ``pyarrow.csv.read_csv`` (multihilo). Memoria ~ unos
pocos bloques; además es más rápido.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pyarrow as pa
import pyarrow.csv as pacsv


def iter_csv_blocks(path: str | Path, block_size: int, parse: pacsv.ParseOptions,
                    convert: pacsv.ConvertOptions) -> Iterator[pa.Table]:
    """Devuelve el CSV como una secuencia de tablas de Arrow, en orden."""
    with open(path, "rb") as f:
        header = f.readline().decode("utf-8-sig").strip()
        names = header.split(parse.delimiter)
        read = pacsv.ReadOptions(use_threads=True, column_names=names,
                                 block_size=min(block_size, 8 << 20))
        tail = b""
        while True:
            chunk = f.read(block_size)
            if chunk:
                data = tail + chunk
                cut = data.rfind(b"\n") + 1
                if cut == 0:          # bloque sin fin de línea: seguir leyendo
                    tail = data
                    continue
                data, tail = data[:cut], data[cut:]
            else:
                data, tail = tail, b""
            if data.strip():
                table = pacsv.read_csv(pa.py_buffer(data), read, parse, convert)
                if table.num_rows:
                    yield table
            if not chunk:
                return
