"""Shared types for the trading module."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class StrategyDimension(str, Enum):
    """The four dimensions of a complete trading strategy."""

    PERCEPTION = "perception"   # 感知
    DECISION = "decision"       # 决策
    EXECUTION = "execution"     # 执行
    RISK = "risk"               # 风控


class TradingMode(str, Enum):
    BACKTEST = "backtest"
    LIVE = "live"


class LiveSessionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"
    OCO = "oco"


class PositionSide(str, Enum):
    LONG = "long"
    SHORT = "short"


# ---------------------------------------------------------------------------
# Core models
# ---------------------------------------------------------------------------


class DimensionAnalysis(BaseModel):
    """Analysis of which strategy dimensions are specified / missing."""

    perception: dict[str, Any] = Field(
        default_factory=dict,
        description="感知配置: {symbol, timeframe, indicators, ...}",
    )
    decision: dict[str, Any] = Field(
        default_factory=dict,
        description="决策配置: {entry_conditions, exit_conditions, ...}",
    )
    execution: dict[str, Any] = Field(
        default_factory=dict,
        description="执行配置: {order_type, position_sizing, ...}",
    )
    risk: dict[str, Any] = Field(
        default_factory=dict,
        description="风控配置: {stop_loss, take_profit, max_drawdown, ...}",
    )

    @property
    def missing_dimensions(self) -> list[StrategyDimension]:
        missing: list[StrategyDimension] = []
        if not self.perception:
            missing.append(StrategyDimension.PERCEPTION)
        if not self.decision:
            missing.append(StrategyDimension.DECISION)
        if not self.execution:
            missing.append(StrategyDimension.EXECUTION)
        if not self.risk:
            missing.append(StrategyDimension.RISK)
        return missing

    @property
    def is_complete(self) -> bool:
        return len(self.missing_dimensions) == 0

    def missing_questions(self) -> list[str]:
        """Generate clarifying questions for missing dimensions."""
        questions: list[str] = []
        if not self.perception:
            questions.append(
                "感知：需要监听哪些交易对？什么时间周期？需要哪些指标数据（如 RSI、MACD、订单簿深度）？"
            )
        if not self.decision:
            questions.append(
                "决策：入场条件是什么？出场条件是什么？是否使用特定技术指标？信号如何过滤？"
            )
        if not self.execution:
            questions.append(
                "执行：使用市价单还是限价单？是一次性建仓还是分批？滑点容忍度是多少？"
            )
        if not self.risk:
            questions.append(
                "风控：每笔仓位比例是多少？止损止盈设置在什么位置？最大回撤容忍度是多少？"
            )
        return questions


class StrategySpec(BaseModel):
    """Complete strategy specification."""

    name: str = Field(..., description="Strategy name")
    description: str = Field(default="", description="Natural language description")
    symbol: str = Field(default="BTC/USDT", description="Trading pair")
    timeframe: str = Field(default="1h", description="Candle timeframe")
    exchange: str = Field(default="bitget", description="Exchange name")
    mode: TradingMode = Field(default=TradingMode.BACKTEST)

    # Dimension analysis
    dimensions: DimensionAnalysis = Field(default_factory=DimensionAnalysis)

    # Generated strategy code
    strategy_code: str = Field(default="", description="Generated NautilusTrader strategy Python code")

    # Backtest parameters
    start_date: str = Field(default="", description="Backtest start date (YYYY-MM-DD)")
    end_date: str = Field(default="", description="Backtest end date (YYYY-MM-DD)")
    initial_capital: float = Field(default=10000.0)

    # Risk parameters
    position_pct: float = Field(default=0.1, description="Position size as fraction of capital")
    stop_loss_pct: float | None = Field(default=None, description="Stop loss percentage")
    take_profit_pct: float | None = Field(default=None, description="Take profit percentage")
    max_drawdown_pct: float = Field(default=0.2, description="Max drawdown before stopping")


class BacktestMetrics(BaseModel):
    """Backtest performance metrics."""

    total_return_pct: float = 0.0
    annual_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate_pct: float = 0.0
    profit_factor: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    equity_curve: list[dict[str, Any]] = Field(default_factory=list)
    raw_metrics: dict[str, Any] = Field(default_factory=dict)


class BacktestResult(BaseModel):
    """Full backtest result."""

    id: str = Field(default="")
    strategy_name: str = ""
    symbol: str = ""
    timeframe: str = ""
    start_date: str = ""
    end_date: str = ""
    initial_capital: float = 0.0
    final_equity: float = 0.0
    metrics: BacktestMetrics = Field(default_factory=BacktestMetrics)
    strategy_code: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    status: str = "completed"
    error_message: str = ""


class LiveTradingStatus(BaseModel):
    """Live trading session status."""

    session_id: str = ""
    strategy_name: str = ""
    symbol: str = ""
    status: LiveSessionStatus = LiveSessionStatus.PENDING
    started_at: str = ""
    current_position: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    total_trades: int = 0
    open_orders: list[dict[str, Any]] = Field(default_factory=list)
    last_error: str = ""


class MarketDataRequest(BaseModel):
    """Market data query."""

    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    since_days: int = 30
    exchange: str = "bitget"


class OHLCVBar(BaseModel):
    """Single OHLCV candle."""

    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class GenerateStrategyRequest(BaseModel):
    """Request to generate a strategy from natural language."""

    description: str = Field(..., description="Natural language strategy description")
    exchange: str = Field(default="bitget")
