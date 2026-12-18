from dataclasses import dataclass
import pandas as pd


@dataclass(slots=True)
class Candle:
    time: pd.Timestamp
    open: float
    high: float
    low: float
    close: float
    volume: int
