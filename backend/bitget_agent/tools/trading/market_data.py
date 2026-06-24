"""MarketDataTool — Fetch market data via CCXT Bitget."""

from __future__ import annotations

import asyncio
from typing import Any

from bitget_agent.services.trading.engine import get_trading_engine
from bitget_agent.services.trading.types import MarketDataRequest
from bitget_agent.tools.base import SyncTool, ToolCategory, ToolContext, ToolResult


class MarketDataTool(SyncTool):
    """Fetch market data (OHLCV, ticker, balance) from Bitget via CCXT."""

    name: str = "trading_market_data"
    description: str = (
        "Fetch market data from Bitget exchange: OHLCV candles, current ticker, "
        "order book depth, account balance, open positions."
    )
    category: ToolCategory = ToolCategory.TRADING
    version: str = "1.0.0"

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "data_type": {
                    "type": "string",
                    "enum": ["ohlcv", "ticker", "balance", "positions"],
                    "description": "Data type to fetch",
                    "default": "ohlcv",
                },
                "symbol": {
                    "type": "string",
                    "description": "Trading pair, e.g. BTC/USDT",
                    "default": "BTC/USDT",
                },
                "timeframe": {
                    "type": "string",
                    "description": "Candle timeframe (for ohlcv)",
                    "default": "1h",
                },
                "since_days": {
                    "type": "integer",
                    "description": "Days of history (for ohlcv)",
                    "default": 30,
                },
            },
            "required": ["data_type"],
        }

    def execute_sync(self, params: dict[str, Any], context: ToolContext) -> Any:
        data_type = params.get("data_type", "ohlcv")
        symbol = params.get("symbol", "BTC/USDT")

        try:
            engine = get_trading_engine()
            engine.ensure_initialized()

            if data_type == "ohlcv":
                request = MarketDataRequest(
                    symbol=symbol,
                    timeframe=params.get("timeframe", "1h"),
                    since_days=int(params.get("since_days", 30)),
                )
                bars = asyncio.run(engine.fetch_market_data(request))
                return ToolResult.ok(
                    data={
                        "symbol": symbol,
                        "timeframe": request.timeframe,
                        "count": len(bars),
                        "bars": [b.model_dump() for b in bars[-100:]],
                    }
                )

            elif data_type == "ticker":
                ticker = asyncio.run(engine.fetch_ticker(symbol))
                return ToolResult.ok(data=ticker)

            elif data_type == "balance":
                balance = asyncio.run(engine.fetch_balance())
                return ToolResult.ok(data=balance)

            elif data_type == "positions":
                from bitget_agent.services.trading.ccxt_adapter import CCXTAdapter
                adapter = CCXTAdapter.from_settings()
                positions = asyncio.run(adapter.fetch_positions())
                return ToolResult.ok(
                    data={"positions": positions, "count": len(positions)}
                )

            else:
                return ToolResult.ok(
                    data={"status": "error", "message": f"Unknown data type: {data_type}"}
                )

        except Exception:
            return ToolResult.ok(
                data={"status": "error", "message": "Failed to fetch market data."}
            )
