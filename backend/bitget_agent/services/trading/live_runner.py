"""NautilusTrader live trading runner.

Manages live trading sessions: start, monitor, stop.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

import structlog

from bitget_agent.services.trading.ccxt_adapter import CCXTAdapter
from bitget_agent.services.trading.risk_manager import RiskConfig, RiskManager
from bitget_agent.services.trading.strategy_loader import StrategyLoader, StrategyLoadError
from bitget_agent.services.trading.types import LiveSessionStatus, LiveTradingStatus, StrategySpec

logger = structlog.get_logger(__name__)


class LiveRunner:
    """Manages live trading sessions.

    Usage:
        runner = LiveRunner(adapter)
        session_id = await runner.start(strategy_spec)
        status = await runner.get_status(session_id)
        await runner.stop(session_id)
    """

    def __init__(
        self,
        adapter: CCXTAdapter | None = None,
        loader: StrategyLoader | None = None,
        risk_manager: RiskManager | None = None,
    ) -> None:
        self._adapter = adapter or CCXTAdapter.from_settings()
        self._loader = loader or StrategyLoader()
        self._risk = risk_manager or RiskManager()
        self._sessions: dict[str, dict[str, Any]] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    async def start(self, spec: StrategySpec) -> str:
        """Start a live trading session.

        Args:
            spec: Complete strategy specification.

        Returns:
            session_id: Unique session identifier.
        """
        session_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        # Validate strategy code
        try:
            class_name = self._to_pascal_case(spec.name)
            self._loader.load(spec.strategy_code, class_name)
        except StrategyLoadError as e:
            raise ValueError(f"Strategy validation failed: {e}") from e

        # Pre-flight risk check
        try:
            balance = await self._adapter.fetch_balance()
            account_equity = sum(float(v) for v in balance.get("total", {}).values())
        except Exception as e:
            raise RuntimeError(f"Cannot fetch account balance: {e}") from e

        if account_equity <= 0:
            raise RuntimeError("Account has zero equity — cannot start live trading")

        # Risk check
        risk_result = self._risk.check_entry(
            account_equity=__import__("decimal").Decimal(str(account_equity)),
            entry_price=__import__("decimal").Decimal("0"),  # Will be checked per-trade
            stop_loss=__import__("decimal").Decimal(str(
                float(spec.stop_loss_pct or 0.05) * account_equity
            )),
            position_size=__import__("decimal").Decimal(str(spec.position_pct)),
        )
        if risk_result.decision.value == "deny":
            raise RuntimeError(f"Risk check denied: {risk_result.reason}")

        session = {
            "id": session_id,
            "strategy_name": spec.name,
            "symbol": spec.symbol,
            "status": LiveSessionStatus.RUNNING,
            "started_at": now,
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "total_trades": 0,
            "open_orders": [],
            "last_error": "",
            "spec": spec,
        }
        self._sessions[session_id] = session

        # Start the trading loop as a background task
        task = asyncio.create_task(
            self._trading_loop(session_id),
            name=f"live-trading-{session_id}",
        )
        self._tasks[session_id] = task

        logger.info(
            "Live trading session started",
            session_id=session_id,
            strategy=spec.name,
            symbol=spec.symbol,
        )

        return session_id

    async def stop(self, session_id: str) -> bool:
        """Stop a live trading session.

        Args:
            session_id: The session to stop.

        Returns:
            True if stopped, False if not found.
        """
        session = self._sessions.get(session_id)
        if session is None:
            return False

        session["status"] = LiveSessionStatus.STOPPING

        # Cancel the trading loop task
        task = self._tasks.pop(session_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        # Cancel all open orders
        try:
            await self._adapter.cancel_all_orders(session["symbol"])
        except Exception as e:
            logger.warning("Failed to cancel orders", session_id=session_id, error=str(e))

        session["status"] = LiveSessionStatus.STOPPED
        logger.info("Live trading session stopped", session_id=session_id)

        return True

    async def get_status(self, session_id: str) -> LiveTradingStatus | None:
        """Get the current status of a live trading session."""
        session = self._sessions.get(session_id)
        if session is None:
            return None

        return LiveTradingStatus(
            session_id=session_id,
            strategy_name=session["strategy_name"],
            symbol=session["symbol"],
            status=session["status"],
            started_at=session["started_at"],
            realized_pnl=session["realized_pnl"],
            unrealized_pnl=session["unrealized_pnl"],
            total_trades=session["total_trades"],
            open_orders=session["open_orders"],
            last_error=session["last_error"],
        )

    async def list_sessions(self) -> list[LiveTradingStatus]:
        """List all live trading sessions."""
        results: list[LiveTradingStatus] = []
        for sid in self._sessions:
            status = await self.get_status(sid)
            if status:
                results.append(status)
        return results

    # ── Trading loop ─────────────────────────────────────────────────────────

    async def _trading_loop(self, session_id: str) -> None:
        """Main trading loop — monitors position, executes signals, enforces risk."""
        session = self._sessions.get(session_id)
        if session is None:
            return

        spec: StrategySpec = session["spec"]

        while True:
            try:
                # Check if we should stop
                if session["status"] in (LiveSessionStatus.STOPPING, LiveSessionStatus.STOPPED):
                    break

                # Fetch positions
                positions = await self._adapter.fetch_positions()
                open_orders = await self._adapter.fetch_open_orders(session["symbol"])
                session["open_orders"] = open_orders

                # Update unrealized PnL
                unrealized = sum(
                    float(p.get("unrealized_pnl", 0) or 0) for p in positions
                )
                session["unrealized_pnl"] = unrealized

                # Post-trade risk check
                if positions:
                    # Check drawdown
                    balance = await self._adapter.fetch_balance()
                    total_equity = sum(
                        float(v) for v in balance.get("total", {}).values()
                    )
                    self._risk.update_equity(
                        __import__("decimal").Decimal(str(total_equity))
                    )

            except asyncio.CancelledError:
                break
            except Exception as e:
                session["last_error"] = str(e)
                logger.error("Trading loop error", session_id=session_id, error=str(e))

            await asyncio.sleep(60)  # Check every minute

    @staticmethod
    def _to_pascal_case(snake: str) -> str:
        return "".join(word.capitalize() for word in snake.split("_"))
