"""TradingEngine — unified backtest/live entry point.

Orchestrates the full trading lifecycle: strategy generation → validation →
backtest/live execution → risk management → results.
"""

from __future__ import annotations

from typing import Any

import structlog

from bitget_agent.services.trading.backtest_runner import BacktestRunner
from bitget_agent.services.trading.ccxt_adapter import CCXTAdapter
from bitget_agent.services.trading.live_runner import LiveRunner
from bitget_agent.services.trading.risk_manager import RiskManager
from bitget_agent.services.trading.strategy_generator import StrategyGenerator
from bitget_agent.services.trading.strategy_loader import StrategyLoader
from bitget_agent.services.trading.types import (
    BacktestResult,
    DimensionAnalysis,
    GenerateStrategyRequest,
    LiveTradingStatus,
    MarketDataRequest,
    OHLCVBar,
    StrategySpec,
    TradingMode,
)

logger = structlog.get_logger(__name__)


class TradingEngine:
    """Unified entry point for all trading operations.

    Usage:
        engine = TradingEngine()
        engine.initialize()  # Set up adapter + loaders

        # Generate a strategy from natural language
        spec = await engine.generate_strategy(
            GenerateStrategyRequest(description="BTC/USDT daily MA crossover")
        )
        if not spec.dimensions.is_complete:
            questions = spec.dimensions.missing_questions()
            # ... ask user ...

        # Run backtest
        result = await engine.run_backtest(spec)

        # Or start live trading
        session_id = await engine.start_live(spec)
    """

    def __init__(self, llm_service: Any = None) -> None:
        self._adapter: CCXTAdapter | None = None
        self._loader: StrategyLoader | None = None
        self._generator: StrategyGenerator | None = None
        self._backtest_runner: BacktestRunner | None = None
        self._live_runner: LiveRunner | None = None
        self._risk_manager: RiskManager | None = None
        self._llm_service = llm_service
        self._initialized = False

    def initialize(self) -> None:
        """Initialize all components. Call once before use."""
        if self._initialized:
            return

        self._adapter = CCXTAdapter.from_settings()
        self._loader = StrategyLoader()
        self._generator = StrategyGenerator(llm_service=self._llm_service)
        self._risk_manager = RiskManager()
        self._backtest_runner = BacktestRunner()
        self._live_runner = LiveRunner(
            adapter=self._adapter,
            loader=self._loader,
            risk_manager=self._risk_manager,
        )
        self._initialized = True
        logger.info("TradingEngine initialized")

    def ensure_initialized(self) -> None:
        if not self._initialized:
            self.initialize()

    # ── Strategy Generation ──────────────────────────────────────────────────

    async def generate_strategy(
        self, request: GenerateStrategyRequest
    ) -> StrategySpec:
        """Generate a strategy from natural language description.

        Returns a StrategySpec. Check `dimensions.is_complete` — if False,
        call `dimensions.missing_questions()` to get clarifying questions.
        """
        self.ensure_initialized()
        return await self._generator.generate(request)  # type: ignore[union-attr]

    async def analyze_dimensions(self, description: str) -> DimensionAnalysis:
        """Quick dimension analysis without generating full strategy code."""
        self.ensure_initialized()
        spec = await self._generator.generate(  # type: ignore[union-attr]
            GenerateStrategyRequest(description=description)
        )
        return spec.dimensions

    # ── Backtest ─────────────────────────────────────────────────────────────

    async def run_backtest(self, spec: StrategySpec) -> BacktestResult:
        """Run a backtest for the given strategy."""
        self.ensure_initialized()

        if not spec.strategy_code:
            return BacktestResult(
                strategy_name=spec.name,
                status="failed",
                error_message="Strategy has no generated code. Call generate_strategy() first.",
            )

        if not spec.dimensions.is_complete:
            return BacktestResult(
                strategy_name=spec.name,
                status="failed",
                error_message=f"Strategy is incomplete. Missing: {spec.dimensions.missing_dimensions}",
            )

        return await self._backtest_runner.run(spec)  # type: ignore[union-attr]

    # ── Live Trading ─────────────────────────────────────────────────────────

    async def start_live(self, spec: StrategySpec) -> str:
        """Start a live trading session. Returns session_id."""
        self.ensure_initialized()

        if not spec.strategy_code:
            raise ValueError("Strategy has no generated code")

        if not spec.dimensions.is_complete:
            raise ValueError(f"Strategy incomplete. Missing: {spec.dimensions.missing_dimensions}")

        return await self._live_runner.start(spec)  # type: ignore[union-attr]

    async def stop_live(self, session_id: str) -> bool:
        """Stop a live trading session."""
        self.ensure_initialized()
        return await self._live_runner.stop(session_id)  # type: ignore[union-attr]

    async def get_live_status(self, session_id: str) -> LiveTradingStatus | None:
        """Get live trading session status."""
        self.ensure_initialized()
        return await self._live_runner.get_status(session_id)  # type: ignore[union-attr]

    async def list_live_sessions(self) -> list[LiveTradingStatus]:
        """List all active live trading sessions."""
        self.ensure_initialized()
        return await self._live_runner.list_sessions()  # type: ignore[union-attr]

    # ── Market Data ──────────────────────────────────────────────────────────

    async def fetch_market_data(self, request: MarketDataRequest) -> list[OHLCVBar]:
        """Fetch OHLCV data for a symbol."""
        self.ensure_initialized()
        return await self._adapter.fetch_ohlcv(  # type: ignore[union-attr]
            symbol=request.symbol,
            timeframe=request.timeframe,
            since_days=request.since_days,
        )

    async def fetch_ticker(self, symbol: str = "BTC/USDT") -> dict[str, Any]:
        """Fetch current ticker."""
        self.ensure_initialized()
        return await self._adapter.fetch_ticker(symbol)  # type: ignore[union-attr]

    async def fetch_balance(self) -> dict[str, Any]:
        """Fetch account balance."""
        self.ensure_initialized()
        return await self._adapter.fetch_balance()  # type: ignore[union-attr]

    # ── Shutdown ─────────────────────────────────────────────────────────────

    async def shutdown(self) -> None:
        """Stop all live sessions and clean up."""
        if self._live_runner:
            sessions = await self._live_runner.list_sessions()
            for s in sessions:
                await self._live_runner.stop(s.session_id)
        self._initialized = False
        logger.info("TradingEngine shut down")


# Module-level singleton (lazy-initialized)
_engine: TradingEngine | None = None


def get_trading_engine(llm_service: Any = None) -> TradingEngine:
    """Get or create the module-level TradingEngine singleton."""
    global _engine
    if _engine is None:
        _engine = TradingEngine(llm_service=llm_service)
    if llm_service and not _engine._initialized:
        _engine._llm_service = llm_service
    return _engine
