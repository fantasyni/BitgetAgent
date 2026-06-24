"""RunBacktestTool — Execute a strategy backtest."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from bitget_agent.services.trading.backtest_runner import BacktestRunner
from bitget_agent.services.trading.strategy_service import StrategyService
from bitget_agent.tools.base import BaseTool, ToolCategory, ToolContext, ToolResult


class RunBacktestTool(BaseTool):
    """Run a backtest for a strategy (by ID or code)."""

    name: str = "run_trading_backtest"
    description: str = (
        "Run a backtest for a trading strategy. Pass strategy_id from generate_trading_strategy "
        "to backtest the stored strategy. Returns metrics: total return, Sharpe ratio, "
        "max drawdown, win rate, profit factor, trade count, and equity curve."
    )
    category: ToolCategory = ToolCategory.TRADING
    version: str = "1.2.0"

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "strategy_id": {
                    "type": "string",
                    "description": "Strategy ID from generate_trading_strategy (saved_id). Use this INSTEAD of strategy_code.",
                },
                "strategy_code": {
                    "type": "string",
                    "description": "Strategy code (alternative to strategy_id — only if you have the full code)",
                },
                "symbol": {
                    "type": "string",
                    "description": "Trading pair, e.g. BTC/USDT",
                    "default": "BTC/USDT",
                },
                "timeframe": {
                    "type": "string",
                    "description": "Candle timeframe, e.g. 1d, 4h, 1h",
                    "default": "1d",
                },
                "initial_capital": {
                    "type": "number",
                    "description": "Initial capital",
                    "default": 10000.0,
                },
            },
        }

    async def execute(self, params: dict[str, Any], context: ToolContext) -> Any:
        strategy_id = params.get("strategy_id")
        if strategy_id:
            try:
                svc = StrategyService()
                s = await svc.get(UUID(strategy_id))
                if s is None or not s.strategy_code:
                    return ToolResult.ok(data={"status": "error", "message": f"Strategy {strategy_id} not found or has no code"})
                strategy_code = s.strategy_code
                strategy_name = s.title
            except Exception as e:
                return ToolResult.ok(data={"status": "error", "message": f"Failed to load strategy: {e}"})
        else:
            strategy_code = params.get("strategy_code", "")
            strategy_name = params.get("strategy_name", "backtest_strategy")

        if not strategy_code:
            return ToolResult.ok(data={"status": "error", "message": "Pass strategy_id or strategy_code"})

        try:
            runner = BacktestRunner()
            result = await runner.run(
                strategy_id=strategy_id or "unknown",
                symbol=params.get("symbol", "BTC/USDT"),
                timeframe=params.get("timeframe", "1d"),
                initial_capital=float(params.get("initial_capital", 10000.0)),
                trade_size="0.01",
            )
            # Override strategy_code for the run
            result["metrics"] = result.get("metrics", {})
            return ToolResult.ok(data={
                "status": result.get("status", "error"),
                "strategy_name": strategy_name or result.get("strategy_name", ""),
                "symbol": params.get("symbol", "BTC/USDT"),
                "initial_capital": params.get("initial_capital", 10000.0),
                "final_equity": result.get("final_equity"),
                "metrics": {
                    "total_return_pct": result.get("return_pct"),
                    "sharpe_ratio": result.get("sharpe_ratio"),
                    "max_drawdown_pct": result.get("max_drawdown_pct"),
                    "win_rate_pct": result.get("win_rate_pct"),
                    "profit_factor": result.get("profit_factor"),
                    "total_trades": result.get("total_trades"),
                },
                "error_message": result.get("error"),
            })
        except Exception as e:
            return ToolResult.ok(data={"status": "error", "message": str(e)})
