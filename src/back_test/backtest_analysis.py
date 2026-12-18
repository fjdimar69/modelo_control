from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from statistics import mean, pstdev
from typing import List, Optional, Sequence, Tuple

from market.buy import Buy
from market.partial_close import PartialClose
from market.position import Position
from market.sell import Sell
from mcpa.estado import EstadoControlador

_PIP_SIZE = Decimal('0.00001')


@dataclass(frozen=True)
class TradeCloseRecord:
    close_time: datetime
    close_price: float
    lots: float
    pnl: float


@dataclass(frozen=True)
class TradeRecord:
    ticket: int
    tipo: str
    open_time: datetime
    open_price: float
    lots_opened: float
    lots_closed: float
    lots_open: float
    pnl_realized: float
    is_closed: bool
    closes: Tuple[TradeCloseRecord, ...]


@dataclass(frozen=True)
class BacktestMetrics:
    n_opened: int
    n_closed: int
    n_open_end: int
    n_buy: int
    n_sell: int
    win_rate: float
    loss_rate: float
    profit_factor: float
    avg_trade: float
    avg_win: float
    avg_loss: float
    expectancy: float
    bn_total: float
    equity_min: float
    equity_max: float
    max_drawdown: float
    sharpe: Optional[float]


@dataclass(frozen=True)
class BacktestAnalysis:
    instantes: List[int]
    equity_before: List[float]
    equity_after: List[float]
    bn_per_step: List[float]
    drawdown_curve: List[float]
    trades: List[TradeRecord]
    metrics: BacktestMetrics


class BacktestAnalyzer:
    """
    Construye un análisis cuantitativo completo de la operativa del backtest.
    """

    def analyze(
        self,
        estados: Sequence[EstadoControlador],
        positions_closed: Sequence[Position],
        positions_open: Sequence[Position],
    ) -> BacktestAnalysis:
        instantes = [e.instante for e in estados]
        equity_before = [
            float(e.eq_antes_operar) if e.eq_antes_operar is not None else 0.0
            for e in estados
        ]
        equity_after = [
            float(e.eq_despues_operar) if e.eq_despues_operar is not None else 0.0
            for e in estados
        ]
        bn_per_step = [
            float(e.bn_al_cerrar) if e.bn_al_cerrar is not None else 0.0
            for e in estados
        ]
        drawdown_curve = self._build_drawdown_curve(equity_after)

        trades_closed = [self._to_trade_record(p, is_closed=True) for p in positions_closed]
        trades_open = [self._to_trade_record(p, is_closed=False) for p in positions_open]
        trades = trades_closed + trades_open

        metrics = self._build_metrics(
            trades=trades,
            bn_per_step=bn_per_step,
            equity_after=equity_after,
            drawdown_curve=drawdown_curve,
        )

        return BacktestAnalysis(
            instantes=instantes,
            equity_before=equity_before,
            equity_after=equity_after,
            bn_per_step=bn_per_step,
            drawdown_curve=drawdown_curve,
            trades=trades,
            metrics=metrics,
        )

    def _to_trade_record(self, pos: Position, is_closed: bool) -> TradeRecord:
        closes = tuple(self._to_close_record(pos, c) for c in pos.closes)
        lots_closed = float(sum((c.lots for c in pos.closes), Decimal('0')))
        pnl_realized = float(sum(c.pnl for c in closes))

        if isinstance(pos, Buy):
            tipo = 'compra'
        elif isinstance(pos, Sell):
            tipo = 'venta'
        else:
            tipo = pos.__class__.__name__.lower()

        return TradeRecord(
            ticket=pos.ticket,
            tipo=tipo,
            open_time=pos.open_time,
            open_price=float(pos.open),
            lots_opened=float(pos.lots),
            lots_closed=lots_closed,
            lots_open=float(pos.lots_open),
            pnl_realized=pnl_realized,
            is_closed=is_closed,
            closes=closes,
        )

    def _to_close_record(self, pos: Position, close: PartialClose) -> TradeCloseRecord:
        if isinstance(pos, Buy):
            pnl = close.lots * (close.close - pos.open) / _PIP_SIZE
        else:
            pnl = close.lots * (pos.open - close.close) / _PIP_SIZE

        return TradeCloseRecord(
            close_time=close.close_time,
            close_price=float(close.close),
            lots=float(close.lots),
            pnl=float(pnl),
        )

    @staticmethod
    def _build_drawdown_curve(equity_after: Sequence[float]) -> List[float]:
        if not equity_after:
            return []

        peak = equity_after[0]
        curve: List[float] = []
        for eq in equity_after:
            if eq > peak:
                peak = eq
            curve.append(peak - eq)
        return curve

    def _build_metrics(
        self,
        trades: Sequence[TradeRecord],
        bn_per_step: Sequence[float],
        equity_after: Sequence[float],
        drawdown_curve: Sequence[float],
    ) -> BacktestMetrics:
        n_opened = len(trades)
        n_closed = sum(1 for t in trades if t.is_closed)
        n_open_end = sum(1 for t in trades if not t.is_closed)
        n_buy = sum(1 for t in trades if t.tipo == 'compra')
        n_sell = sum(1 for t in trades if t.tipo == 'venta')

        closed_pnls = [t.pnl_realized for t in trades if t.is_closed]
        wins = [p for p in closed_pnls if p > 0]
        losses = [p for p in closed_pnls if p < 0]

        win_rate = (len(wins) / n_closed) if n_closed > 0 else 0.0
        loss_rate = (len(losses) / n_closed) if n_closed > 0 else 0.0

        gross_profit = sum(wins)
        gross_loss_abs = abs(sum(losses))
        if gross_loss_abs > 0:
            profit_factor = gross_profit / gross_loss_abs
        elif gross_profit > 0:
            profit_factor = float('inf')
        else:
            profit_factor = 0.0

        avg_trade = mean(closed_pnls) if closed_pnls else 0.0
        avg_win = mean(wins) if wins else 0.0
        avg_loss = mean(losses) if losses else 0.0
        expectancy = avg_trade

        bn_total = float(sum(bn_per_step))
        equity_min = min(equity_after) if equity_after else 0.0
        equity_max = max(equity_after) if equity_after else 0.0
        max_drawdown = max(drawdown_curve) if drawdown_curve else 0.0

        sharpe = self._compute_sharpe(bn_per_step)

        return BacktestMetrics(
            n_opened=n_opened,
            n_closed=n_closed,
            n_open_end=n_open_end,
            n_buy=n_buy,
            n_sell=n_sell,
            win_rate=win_rate,
            loss_rate=loss_rate,
            profit_factor=profit_factor,
            avg_trade=avg_trade,
            avg_win=avg_win,
            avg_loss=avg_loss,
            expectancy=expectancy,
            bn_total=bn_total,
            equity_min=equity_min,
            equity_max=equity_max,
            max_drawdown=max_drawdown,
            sharpe=sharpe,
        )

    @staticmethod
    def _compute_sharpe(returns: Sequence[float]) -> Optional[float]:
        if len(returns) < 2:
            return None

        sigma = pstdev(returns)
        if sigma == 0:
            return None

        mu = mean(returns)
        return (mu / sigma) * math.sqrt(len(returns))
