"""Strategy CRUD API endpoints."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from datetime import timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from bitget_agent.services.auth.deps import get_current_user_id

router = APIRouter(prefix="/strategies", tags=["strategies"])


def _load_trading_module(filename: str, module_name: str) -> Any:
    module = sys.modules.get(module_name)
    if module is not None:
        return module

    path = Path(__file__).resolve().parents[2] / "services" / "trading" / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load trading module {filename}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _new_strategy_service() -> Any:
    module = _load_trading_module(
        "strategy_service.py",
        "bitget_agent._strategy_service_direct",
    )
    return module.StrategyService()


def get_strategy_chat_service() -> Any:
    module = _load_trading_module(
        "strategy_chat_service.py",
        "bitget_agent._strategy_chat_service_direct",
    )
    return module.get_strategy_chat_service()


# ── Request/Response schemas ────────────────────────────────────────────────

class CreateStrategyRequest(BaseModel):
    description: str = Field(..., description="策略自然语言描述")


class UpdateStrategyRequest(BaseModel):
    title: Optional[str] = Field(default=None, description="策略标题")
    description: Optional[str] = Field(default=None, description="策略内容描述")
    strategy_code: Optional[str] = Field(default=None, description="策略脚本")
    backtest_return_pct: Optional[float] = Field(default=None, description="回测收益率")
    live_return_pct: Optional[float] = Field(default=None, description="实盘收益率")
    backtest_max_drawdown_pct: Optional[float] = Field(default=None, description="回测最大回撤")
    live_max_drawdown_pct: Optional[float] = Field(default=None, description="实盘最大回撤")
    total_trades: Optional[int] = Field(default=None, description="交易次数")
    market_type: Optional[str] = Field(default=None, description="spot / contract")
    execution_mode: Optional[str] = Field(default=None, description="signal_only / follow_trade")
    user_config_json: Optional[str] = Field(default=None, description="用户可调参数 JSON")


class StrategyResponse(BaseModel):
    id: str
    title: str
    description: Optional[str]
    backtest_return_pct: Optional[float]
    live_return_pct: Optional[float]
    backtest_max_drawdown_pct: Optional[float]
    live_max_drawdown_pct: Optional[float]
    total_trades: int
    strategy_code: Optional[str]
    market_type: str = "contract"
    execution_mode: str = "signal_only"
    user_config_json: Optional[str] = None
    created_at: str
    updated_at: str

    @classmethod
    def from_model(cls, s) -> "StrategyResponse":
        return cls(
            id=str(s.id),
            title=s.title,
            description=s.description,
            backtest_return_pct=s.backtest_return_pct,
            live_return_pct=s.live_return_pct,
            backtest_max_drawdown_pct=s.backtest_max_drawdown_pct,
            live_max_drawdown_pct=s.live_max_drawdown_pct,
            total_trades=s.total_trades,
            strategy_code=s.strategy_code,
            market_type=getattr(s, "market_type", "contract"),
            execution_mode=getattr(s, "execution_mode", "signal_only"),
            user_config_json=getattr(s, "user_config_json", None),
            created_at=s.created_at.replace(tzinfo=timezone.utc).isoformat() if s.created_at else "",
            updated_at=s.updated_at.replace(tzinfo=timezone.utc).isoformat() if s.updated_at else "",
        )


class StrategyListResponse(BaseModel):
    items: list[StrategyResponse]
    total: int
    page: int
    size: int


class StrategyChatSessionResponse(BaseModel):
    strategy_id: str
    chat_session_id: str
    created: bool


class StrategyCodeProposalResponse(BaseModel):
    id: str
    strategy_id: str
    chat_session_id: str | None = None
    title: str | None = None
    summary: str | None = None
    proposed_code: str
    status: str

    @classmethod
    def from_model(cls, proposal) -> "StrategyCodeProposalResponse":
        return cls(
            id=str(proposal.id),
            strategy_id=str(proposal.strategy_id),
            chat_session_id=(
                str(proposal.chat_session_id) if proposal.chat_session_id else None
            ),
            title=proposal.title,
            summary=proposal.summary,
            proposed_code=proposal.proposed_code,
            status=proposal.status,
        )


class StrategyCodeProposalApplyResponse(BaseModel):
    strategy: StrategyResponse
    proposal: StrategyCodeProposalResponse


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.post("", response_model=StrategyResponse)
async def create_strategy(request: CreateStrategyRequest) -> StrategyResponse:
    """Create a strategy from natural language description."""
    if not request.description.strip():
        raise HTTPException(status_code=400, detail="description is required")

    svc = _new_strategy_service()
    strategy = await svc.create(request.description.strip())
    return StrategyResponse.from_model(strategy)


@router.get("", response_model=StrategyListResponse)
async def list_strategies(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
) -> StrategyListResponse:
    """List strategies with pagination."""
    svc = _new_strategy_service()
    items, total = await svc.list(page=page, size=size)
    return StrategyListResponse(
        items=[StrategyResponse.from_model(s) for s in items],
        total=total,
        page=page,
        size=size,
    )


_symbol_cache: dict[str, tuple[float, list[str]]] = {}

@router.get("/market-data/symbols")
async def get_symbols(
    market_type: str = Query(default="spot", description="spot / swap"),
    quote: str = Query(default="USDT", description="Quote currency"),
) -> dict[str, Any]:
    """Get available trading pairs from Bitget (cached 10 min)."""
    import time
    cache_key = f"{market_type}_{quote}"
    cached = _symbol_cache.get(cache_key)
    if cached and time.time() - cached[0] < 600:
        return {"symbols": cached[1], "count": len(cached[1]), "market_type": market_type, "cached": True}

    import ccxt, requests
    try:
        ex = ccxt.bitget({"hostname": "bitget.com", "options": {"defaultType": market_type}})
        ex.session = requests.Session()
        ex.session.verify = True
        markets = ex.load_markets()
        if market_type == "swap":
            symbols = sorted([k.replace(":USDT", "") for k, v in markets.items()
                if v.get("swap") and v.get("active") and v.get("linear") and f"/{quote}:{quote}" in k])
        else:
            symbols = sorted([k for k, v in markets.items()
                if v.get("spot") and v.get("active") and f"/{quote}" in k])
        _symbol_cache[cache_key] = (time.time(), symbols)
        return {"symbols": symbols, "count": len(symbols), "market_type": market_type, "cached": False}
    except Exception as e:
        if cached:
            return {"symbols": cached[1], "count": len(cached[1]), "market_type": market_type, "cached": True, "stale": True}
        raise HTTPException(status_code=500, detail=f"Failed to fetch symbols: {e}")


@router.get("/generate-prompt")
async def get_generate_prompt() -> dict[str, str]:
    """Return the LLM prompt template used for strategy code generation."""
    from bitget_agent.services.trading.strategy_generator import COPY_SYSTEM_PROMPT
    return {"prompt": COPY_SYSTEM_PROMPT}


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(strategy_id: UUID) -> StrategyResponse:
    """Get a single strategy."""
    svc = _new_strategy_service()
    strategy = await svc.get(strategy_id)
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return StrategyResponse.from_model(strategy)


@router.put("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(strategy_id: UUID, request: UpdateStrategyRequest) -> StrategyResponse:
    """Update strategy fields."""
    svc = _new_strategy_service()
    strategy = await svc.update(
        strategy_id,
        **request.model_dump(exclude_none=True),
    )
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return StrategyResponse.from_model(strategy)


@router.delete("/{strategy_id}")
async def delete_strategy(strategy_id: UUID) -> dict[str, str]:
    """Delete a strategy."""
    svc = _new_strategy_service()
    ok = await svc.delete(strategy_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return {"status": "deleted", "id": str(strategy_id)}


@router.post("/{strategy_id}/generate-code", response_model=StrategyResponse)
async def regenerate_code(strategy_id: UUID) -> StrategyResponse:
    """Re-generate strategy code from stored description."""
    svc = _new_strategy_service()
    strategy = await svc.generate_code(strategy_id)
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return StrategyResponse.from_model(strategy)


@router.post(
    "/{strategy_id}/chat-session",
    response_model=StrategyChatSessionResponse,
)
async def create_strategy_chat_session(
    strategy_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    service: Any = Depends(get_strategy_chat_service),
) -> StrategyChatSessionResponse:
    """Get or create the dedicated chat session bound to a strategy."""
    binding = await service.get_or_create_chat_session(strategy_id, user_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return StrategyChatSessionResponse(
        strategy_id=str(binding.strategy_id),
        chat_session_id=str(binding.chat_session_id),
        created=binding.created,
    )


@router.post(
    "/{strategy_id}/code-proposals/{proposal_id}/apply",
    response_model=StrategyCodeProposalApplyResponse,
)
async def apply_strategy_code_proposal(
    strategy_id: UUID,
    proposal_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    service: Any = Depends(get_strategy_chat_service),
) -> StrategyCodeProposalApplyResponse:
    """Apply a stored strategy code proposal to the target strategy."""
    result = await service.apply_strategy_code_proposal(
        strategy_id=strategy_id,
        proposal_id=proposal_id,
        user_id=user_id,
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Strategy or proposal not found",
        )
    return StrategyCodeProposalApplyResponse(
        strategy=StrategyResponse.from_model(result.strategy),
        proposal=StrategyCodeProposalResponse.from_model(result.proposal),
    )


# ── Backtest ────────────────────────────────────────────────────────────

class BacktestRequest(BaseModel):
    symbol: str = "BTC/USDT"
    timeframe: str = "1d"
    start_date: str = ""
    end_date: str = ""
    initial_capital: float = 10000.0
    trade_size: str = "0.01"
    strategy_config: dict[str, Any] = Field(default_factory=dict)


@router.post("/{strategy_id}/backtest")
async def run_backtest(strategy_id: UUID, request: BacktestRequest) -> dict[str, Any]:
    """Run a NautilusTrader backtest for a strategy."""
    from bitget_agent.services.trading.backtest_runner import BacktestRunner
    runner = BacktestRunner()
    return await runner.run(
        strategy_id=str(strategy_id),
        symbol=request.symbol,
        timeframe=request.timeframe,
        start_date=request.start_date,
        end_date=request.end_date,
        initial_capital=request.initial_capital,
        trade_size=request.trade_size,
        strategy_config=request.strategy_config,
    )


@router.get("/{strategy_id}/backtests")
async def list_backtests(strategy_id: UUID) -> dict[str, Any]:
    """Get backtest history for a strategy."""
    from bitget_agent.services.trading.backtest_runner import BacktestRunner
    runner = BacktestRunner()
    records = await runner.get_history(str(strategy_id))
    return {"records": records, "total": len(records)}


@router.get("/backtests/{record_id}")
async def get_backtest(record_id: UUID) -> dict[str, Any]:
    """Get a single backtest record."""
    from bitget_agent.services.trading.backtest_runner import BacktestRunner
    runner = BacktestRunner()
    record = await runner.get_record(str(record_id))
    if record is None:
        raise HTTPException(status_code=404, detail="Backtest record not found")
    return record
