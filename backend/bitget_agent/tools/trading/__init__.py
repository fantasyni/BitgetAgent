"""Trading tools — Agent-invocable tools for strategy generation, backtesting, and live trading."""

from __future__ import annotations

from bitget_agent.tools.trading.generate_strategy import GenerateStrategyTool
from bitget_agent.tools.trading.market_data import MarketDataTool
from bitget_agent.tools.trading.run_backtest import RunBacktestTool
from bitget_agent.tools.trading.run_live import RunLiveTradingTool

__all__ = [
    "GenerateStrategyTool",
    "RunBacktestTool",
    "RunLiveTradingTool",
    "MarketDataTool",
]
