"""Conversión de velas OHLC o ticks a range bars ancladas a múltiplos de R."""
from .builder import RangeBarBatch, RangeBarBuilder, TickRangeBarBuilder
from .candles import (CandleBatch, CandleSource, CsvCandleSource, MemoryCandleSource,
                      ParquetCandleSource, csv_to_parquet)
from .config import PriceSide, RangeBarConfig
from .pipeline import (range_bars_from_csv, range_bars_from_ticks_csv, range_bars_to_csv, run,
                       run_builder, run_ticks, to_dataframe)
from .ticks import (CsvTickSource, MemoryTickSource, ParquetTickSource, TickBatch, TickSource,
                    ticks_csv_to_parquet)

__all__ = [
    # velas
    "CandleBatch", "CandleSource", "CsvCandleSource", "MemoryCandleSource",
    "ParquetCandleSource", "csv_to_parquet", "RangeBarBuilder", "run", "range_bars_from_csv",
    # ticks
    "TickBatch", "TickSource", "CsvTickSource", "MemoryTickSource", "ParquetTickSource",
    "ticks_csv_to_parquet", "TickRangeBarBuilder", "run_ticks", "range_bars_from_ticks_csv",
    # común
    "PriceSide", "RangeBarBatch", "RangeBarConfig", "run_builder", "to_dataframe",
    "range_bars_to_csv",
]
