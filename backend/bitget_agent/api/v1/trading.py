"""Trading API endpoints — strategy generation, backtest, live trading, market data."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from bitget_agent.services.trading.engine import get_trading_engine
from bitget_agent.services.trading.types import (
    GenerateStrategyRequest,
    MarketDataRequest,
    StrategySpec,
    TradingMode,
)

router = APIRouter(prefix="/trading", tags=["trading"])


# ── Strategy ────────────────────────────────────────────────────────────────

@router.post("/strategies/generate")
async def generate_strategy(request: GenerateStrategyRequest) -> dict[str, Any]:
    """Generate a trading strategy from natural language description.

    Returns either a complete strategy or clarifying questions for missing dimensions.
    """
    engine = get_trading_engine()
    engine.ensure_initialized()

    spec = await engine.generate_strategy(request)

    return {
        "status": "complete" if spec.dimensions.is_complete else "incomplete",
        "strategy_name": spec.name,
        "description": spec.description,
        "symbol": spec.symbol,
        "timeframe": spec.timeframe,
        "dimensions": {
            "perception": spec.dimensions.perception,
            "decision": spec.dimensions.decision,
            "execution": spec.dimensions.execution,
            "risk": spec.dimensions.risk,
        },
        "strategy_code": spec.strategy_code,
        "missing_dimensions": [d.value for d in spec.dimensions.missing_dimensions],
        "questions": spec.dimensions.missing_questions() if not spec.dimensions.is_complete else [],
    }


@router.post("/strategies/generate-code")
async def generate_strategy_code(request: GenerateStrategyRequest) -> dict[str, Any]:
    """Generate only the strategy code from NL description (for confirmation)."""
    engine = get_trading_engine()
    engine.ensure_initialized()

    spec = await engine.generate_strategy(request)
    return {
        "strategy_name": spec.name,
        "strategy_code": spec.strategy_code,
        "dimensions_complete": spec.dimensions.is_complete,
        "missing": [d.value for d in spec.dimensions.missing_dimensions],
    }


# ── Backtest ────────────────────────────────────────────────────────────────

@router.post("/backtest")
async def run_backtest(request: dict[str, Any]) -> dict[str, Any]:
    """Run a backtest for a strategy."""
    strategy_code = request.get("strategy_code", "")
    if not strategy_code:
        raise HTTPException(status_code=400, detail="strategy_code is required")

    engine = get_trading_engine()
    engine.ensure_initialized()

    spec = StrategySpec(
        name=request.get("strategy_name", "backtest"),
        symbol=request.get("symbol", "BTC/USDT"),
        timeframe=request.get("timeframe", "1d"),
        mode=TradingMode.BACKTEST,
        strategy_code=strategy_code,
        start_date=request.get("start_date", ""),
        initial_capital=float(request.get("initial_capital", 10000.0)),
        position_pct=float(request.get("position_pct", 0.1)),
        stop_loss_pct=float(request.get("stop_loss_pct", 0.05)) if request.get("stop_loss_pct") else None,
        take_profit_pct=float(request.get("take_profit_pct", 0.15)) if request.get("take_profit_pct") else None,
    )

    result = await engine.run_backtest(spec)
    return result.model_dump()


# ── Live Trading ────────────────────────────────────────────────────────────

@router.post("/live/start")
async def start_live(request: dict[str, Any]) -> dict[str, Any]:
    """Start a live trading session."""
    strategy_code = request.get("strategy_code", "")
    if not strategy_code:
        raise HTTPException(status_code=400, detail="strategy_code is required")

    engine = get_trading_engine()
    engine.ensure_initialized()

    spec = StrategySpec(
        name=request.get("strategy_name", "live"),
        symbol=request.get("symbol", "BTC/USDT"),
        mode=TradingMode.LIVE,
        strategy_code=strategy_code,
        position_pct=float(request.get("position_pct", 0.1)),
        stop_loss_pct=float(request.get("stop_loss_pct", 0.05)) if request.get("stop_loss_pct") else None,
    )

    try:
        session_id = await engine.start_live(spec)
        return {"status": "started", "session_id": session_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/live/stop")
async def stop_live(request: dict[str, Any]) -> dict[str, Any]:
    """Stop a live trading session."""
    session_id = request.get("session_id", "")
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")

    engine = get_trading_engine()
    engine.ensure_initialized()

    ok = await engine.stop_live(session_id)
    return {"status": "stopped" if ok else "not_found", "session_id": session_id}


@router.get("/live/status/{session_id}")
async def get_live_status(session_id: str) -> dict[str, Any]:
    """Get live trading session status."""
    engine = get_trading_engine()
    engine.ensure_initialized()

    status = await engine.get_live_status(session_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
    return status.model_dump()


@router.get("/live/sessions")
async def list_live_sessions() -> dict[str, Any]:
    """List all live trading sessions."""
    engine = get_trading_engine()
    engine.ensure_initialized()

    sessions = await engine.list_live_sessions()
    return {"sessions": [s.model_dump() for s in sessions], "count": len(sessions)}


# ── Market Data ─────────────────────────────────────────────────────────────

@router.get("/market-data/ohlcv")
async def get_ohlcv(
    symbol: str = "BTC/USDT",
    timeframe: str = "1h",
    since_days: int = 30,
) -> dict[str, Any]:
    """Fetch OHLCV candles from Bitget."""
    engine = get_trading_engine()
    engine.ensure_initialized()

    request = MarketDataRequest(symbol=symbol, timeframe=timeframe, since_days=since_days)
    bars = await engine.fetch_market_data(request)
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "count": len(bars),
        "bars": [b.model_dump() for b in bars[-200:]],
    }


@router.get("/market-data/ticker")
async def get_ticker(symbol: str = "BTC/USDT") -> dict[str, Any]:
    """Fetch current ticker."""
    engine = get_trading_engine()
    engine.ensure_initialized()
    return await engine.fetch_ticker(symbol)


@router.get("/balance")
async def get_balance() -> dict[str, Any]:
    """Fetch account balance."""
    engine = get_trading_engine()
    engine.ensure_initialized()
    return await engine.fetch_balance()
