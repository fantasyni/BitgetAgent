"""RunLiveTradingTool — Start/stop live trading."""

from __future__ import annotations

import asyncio
from typing import Any

from bitget_agent.services.trading.engine import get_trading_engine
from bitget_agent.services.trading.types import StrategySpec, TradingMode
from bitget_agent.tools.base import SyncTool, ToolCategory, ToolContext, ToolResult


class RunLiveTradingTool(SyncTool):
    """Start/stop live trading sessions."""

    name: str = "live_trading"
    description: str = (
        "Manage live trading sessions: start, stop, check status. Requires Bitget API keys configured."
    )
    category: ToolCategory = ToolCategory.TRADING
    version: str = "1.0.0"

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["start", "stop", "status", "list"],
                    "description": "Action: start, stop, status, list",
                },
                "strategy_code": {
                    "type": "string",
                    "description": "Strategy code (required for start)",
                },
                "strategy_name": {
                    "type": "string",
                    "description": "Strategy name (required for start)",
                },
                "symbol": {
                    "type": "string",
                    "description": "Trading pair",
                    "default": "BTC/USDT",
                },
                "session_id": {
                    "type": "string",
                    "description": "Session ID (required for stop/status)",
                },
            },
            "required": ["action"],
        }

    def execute_sync(self, params: dict[str, Any], context: ToolContext) -> Any:
        action = params.get("action", "status")

        try:
            engine = get_trading_engine()
            engine.ensure_initialized()

            if action == "start":
                strategy_code = params.get("strategy_code", "")
                if not strategy_code:
                    return ToolResult.ok(
                        data={"status": "error", "message": "strategy_code is required to start"}
                    )
                spec = StrategySpec(
                    name=params.get("strategy_name", "live_strategy"),
                    symbol=params.get("symbol", "BTC/USDT"),
                    mode=TradingMode.LIVE,
                    strategy_code=strategy_code,
                )
                session_id = asyncio.run(engine.start_live(spec))
                return ToolResult.ok(
                    data={"status": "started", "session_id": session_id}
                )

            elif action == "stop":
                session_id = params.get("session_id", "")
                if not session_id:
                    return ToolResult.ok(
                        data={"status": "error", "message": "session_id is required to stop"}
                    )
                ok = asyncio.run(engine.stop_live(session_id))
                return ToolResult.ok(
                    data={"status": "stopped" if ok else "not_found", "session_id": session_id}
                )

            elif action == "status":
                session_id = params.get("session_id", "")
                if not session_id:
                    return ToolResult.ok(
                        data={"status": "error", "message": "session_id is required"}
                    )
                status = asyncio.run(engine.get_live_status(session_id))
                if status is None:
                    return ToolResult.ok(data={"status": "not_found"})
                return ToolResult.ok(data=status.model_dump())

            else:
                sessions = asyncio.run(engine.list_live_sessions())
                return ToolResult.ok(
                    data={"sessions": [s.model_dump() for s in sessions], "count": len(sessions)}
                )

        except Exception:
            return ToolResult.ok(
                data={"status": "error", "message": "Live trading operation failed."}
            )
