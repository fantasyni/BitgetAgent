"""Trading module — NautilusTrader + CCXT Bitget integration.

Provides:
- Strategy generation from natural language (感知→决策→执行→风控)
- Backtest execution with CCXT Bitget historical data
- Live trading with real-time risk management
- Market data fetching (OHLCV, order book, ticker)
"""

from __future__ import annotations

from bitget_agent.services.trading.engine import TradingEngine, get_trading_engine
from bitget_agent.services.trading.types import (
    BacktestMetrics,
    BacktestResult,
    DimensionAnalysis,
    GenerateStrategyRequest,
    LiveTradingStatus,
    MarketDataRequest,
    StrategyDimension,
    StrategySpec,
    TradingMode,
)

__all__ = [
    "TradingEngine",
    "get_trading_engine",
    "StrategySpec",
    "StrategyDimension",
    "DimensionAnalysis",
    "GenerateStrategyRequest",
    "BacktestResult",
    "BacktestMetrics",
    "LiveTradingStatus",
    "MarketDataRequest",
    "TradingMode",
]
