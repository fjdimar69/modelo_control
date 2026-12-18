"""
script para convertir CSV de velas o de ticks en CSV de range bars.

Línea de comandos: CSV de velas o de ticks -> CSV de range bars.

    python -m rangebars velas.csv rangebars.csv --r-pips 100 --digits 5
    python -m rangebars ticks.csv rangebars.csv --r-pips 100 --digits 5 --price bid

El tipo de entrada se detecta por la cabecera (columna 'bid' -> ticks).

Sin argumentos (``python -m rangebars``) se ejecuta ``hand_main()``, que usa
los valores escritos a mano dentro de esa función.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    # Ejecutado directamente (python rangebars/__main__.py o botón "Run" del IDE):
    # se añade la carpeta que contiene 'rangebars' al path y se importa el paquete.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from rangebars.pipeline import (range_bars_from_csv, range_bars_from_ticks_csv,
                                    range_bars_to_csv)
else:
    # Ejecutado como módulo: python -m rangebars
    from .pipeline import range_bars_from_csv, range_bars_from_ticks_csv, range_bars_to_csv


def detect_input(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        header = f.readline().strip().lower().split(";")
    if "bid" in header:
        return "ticks"
    if {"open", "high", "low", "close"} <= set(header):
        return "candles"
    raise SystemExit(f"Cabecera no reconocida en {path}: {header}")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m rangebars",
                                description="Convierte velas OHLC o ticks (CSV) en range bars (CSV).")
    p.add_argument("entrada", help="CSV de velas (time;open;high;low;close;volume) "
                                   "o de ticks (time;bid;ask;volume)")
    p.add_argument("salida", help="CSV de range bars a generar")
    p.add_argument("--r-pips", type=int, required=True, help="tamaño R en pips (p. ej. 50, 100)")
    p.add_argument("--digits", type=int, required=True, help="decimales del precio (5, 3...)")
    p.add_argument("--input", choices=["auto", "candles", "ticks"], default="auto")
    p.add_argument("--price", choices=["bid", "ask", "mid"], default="bid",
                   help="solo ticks: precio usado (por defecto bid, como los gráficos de MT)")
    p.add_argument("--all-ticks", action="store_true",
                   help="solo ticks: volume cuenta todos los ticks (por defecto solo los "
                        "ticks en los que cambia el precio usado)")
    p.add_argument("--candle-duration-s", type=int, default=60, help="solo velas")
    p.add_argument("--gap-threshold-s", type=int, default=3600)
    p.add_argument("--block-size-mb", type=int, default=0,
                   help="leer el CSV en bloques de N MB (0 = todo de una vez)")
    a = p.parse_args()

    convert(a.entrada, a.salida, r_pips=a.r_pips, digits=a.digits, input_type=a.input,
            price=a.price, all_ticks=a.all_ticks, candle_duration_s=a.candle_duration_s,
            gap_threshold_s=a.gap_threshold_s, block_size_mb=a.block_size_mb)


def convert(entrada: str, salida: str, *, r_pips: int, digits: int, input_type: str = "auto",
            price: str = "bid", all_ticks: bool = False, candle_duration_s: int = 60,
            gap_threshold_s: int = 3600, block_size_mb: int = 0) -> None:
    """Hace el trabajo común de ``main`` y ``hand_main``: lee, convierte y escribe."""
    kind = detect_input(entrada) if input_type == "auto" else input_type
    block = (block_size_mb << 20) or None
    t0 = time.perf_counter()
    if kind == "ticks":
        df = range_bars_from_ticks_csv(entrada, r_pips, digits, price=price,
                                       n_price_ticks=not all_ticks,
                                       gap_threshold_s=gap_threshold_s, block_size=block)
    else:
        df = range_bars_from_csv(entrada, r_pips, digits,
                                 candle_duration_s=candle_duration_s,
                                 gap_threshold_s=gap_threshold_s, block_size=block)
    range_bars_to_csv(df, salida, digits)
    print(f"[{kind}] {len(df):,} range bars -> {salida} ({time.perf_counter() - t0:.2f} s)")


def hand_main() -> None:
    """Igual que ``main`` pero con los parámetros escritos aquí, sin línea de comandos.
    Edita los valores y ejecuta:  python -m rangebars   (sin argumentos)."""
    
    
    # --- ficheros ----------------------------------------------------------
    entrada = "data/ticks/ticks_EURUSD_2020a2025.csv"    # CSV de ticks: time;bid;ask;volume
    salida = "data/EURUSD_200_ticks_2020_2025.csv"       # CSV de range bars a generar
    
    """ Opcion más robusta para espcificar rutas relativas al proyecto, sin depender del directorio actual:
    from pathlib import Path

    BASE_DIR = Path(__file__).resolve().parents[1]  # modelo_control
    entrada = BASE_DIR / "data" / "ticks" / "ticks_EURUSD_2020a2025.csv"
    salida = BASE_DIR / "data" / "ticks" / "rangebars_EURUSD.csv"
    """

    # --- range bars --------------------------------------------------------
    r_pips = 100                          # tamaño R en pips (p. ej. 50, 100)
    digits = 5                            # decimales del precio (5 EURUSD, 3 USDJPY)
    input_type = "ticks"                  # "auto", "candles" o "ticks"
    # --- solo ticks --------------------------------------------------------
    price = "bid"                         # "bid", "ask" o "mid"
    all_ticks = False                     # False: volume cuenta solo ticks que cambian el precio
    # --- solo velas --------------------------------------------------------
    candle_duration_s = 60                # duración de cada vela en segundos
    # --- comunes -----------------------------------------------------------
    gap_threshold_s = 3600                # hueco de más de N segundos -> gap=1
    block_size_mb = 0                     # 0 = leer todo de una vez; p. ej. 64 para streaming

    convert(entrada, salida, r_pips=r_pips, digits=digits, input_type=input_type,
            price=price, all_ticks=all_ticks, candle_duration_s=candle_duration_s,
            gap_threshold_s=gap_threshold_s, block_size_mb=block_size_mb)

if __name__ == "__main__":
    if len(sys.argv) == 1:
        hand_main()
    else:
        main()
