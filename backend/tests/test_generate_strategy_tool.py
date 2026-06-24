from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from bitget_agent.services.trading.types import DimensionAnalysis
from bitget_agent.tools.base import ToolContext
from bitget_agent.tools.trading.generate_strategy import GenerateStrategyTool


def _valid_strategy_code() -> str:
    return """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.model.data import Bar


class SmartMeanReversionWindowPlusConfig(StrategyConfig, frozen=True):
    instrument_id: str = ""
    bar_type: str = ""


class SmartMeanReversionWindowPlus(Strategy):
    def __init__(self, config: SmartMeanReversionWindowPlusConfig):
        super().__init__(config)

    def on_start(self):
        pass

    def on_bar(self, bar: Bar):
        pass

    def on_stop(self):
        pass
""".strip()


def _complete_spec(strategy_code: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        name="smart_mean_reversion_window_plus",
        symbol="BTC/USDT",
        timeframe="1d",
        initial_capital=10000.0,
        strategy_code=strategy_code or _valid_strategy_code(),
        dimensions=DimensionAnalysis(
            perception={"symbol": "BTC/USDT"},
            decision={"entry_conditions": ["mean reversion"]},
            execution={"order_type": "market"},
            risk={"stop_loss": 0.05},
        ),
    )


@pytest.mark.asyncio
async def test_generate_strategy_tool_marks_validated_when_backtest_has_trades() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id="u1", session_id="s1")
    spec = _complete_spec()
    saved = SimpleNamespace(id=uuid4())

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ), patch(
        "bitget_agent.services.trading.strategy_service.StrategyService",
        return_value=SimpleNamespace(create_from_spec=AsyncMock(return_value=saved)),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.BacktestRunner",
        return_value=SimpleNamespace(
            run=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": str(uuid4()),
                    "total_trades": 3,
                    "return_pct": 12.5,
                }
            )
        ),
    ):
        result = await tool.execute({"description": "Build a mean reversion strategy"}, context)

    assert result.success is True
    assert result.data["status"] == "validated"
    assert result.data["strategy_id"] == str(saved.id)
    assert result.data["backtest"]["total_trades"] == 3
    assert result.data["message"].startswith("Strategy validated")


@pytest.mark.asyncio
async def test_generate_strategy_tool_marks_backtested_no_trades_when_backtest_has_zero_trades() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id="u1", session_id="s1")
    spec = _complete_spec()
    saved = SimpleNamespace(id=uuid4())

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ), patch(
        "bitget_agent.services.trading.strategy_service.StrategyService",
        return_value=SimpleNamespace(create_from_spec=AsyncMock(return_value=saved)),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.BacktestRunner",
        return_value=SimpleNamespace(
            run=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": str(uuid4()),
                    "total_trades": 0,
                    "return_pct": 0.0,
                }
            )
        ),
    ):
        result = await tool.execute({"description": "Build a mean reversion strategy"}, context)

    assert result.success is True
    assert result.data["status"] == "backtested_no_trades"
    assert result.data["backtest"]["total_trades"] == 0
    assert "no trades were produced" in result.data["message"].lower()


@pytest.mark.asyncio
async def test_generate_strategy_tool_marks_backtest_failed_when_runner_fails() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id="u1", session_id="s1")
    spec = _complete_spec()
    saved = SimpleNamespace(id=uuid4())

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ), patch(
        "bitget_agent.services.trading.strategy_service.StrategyService",
        return_value=SimpleNamespace(create_from_spec=AsyncMock(return_value=saved)),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.BacktestRunner",
        return_value=SimpleNamespace(
            run=AsyncMock(
                return_value={
                    "status": "failed",
                    "error": "boom",
                    "total_trades": 0,
                }
            )
        ),
    ):
        result = await tool.execute({"description": "Build a mean reversion strategy"}, context)

    assert result.success is True
    assert result.data["status"] == "backtest_failed"
    assert result.data["backtest"]["status"] == "failed"
    assert "validation backtest failed" in result.data["message"].lower()


@pytest.mark.asyncio
async def test_generate_strategy_tool_returns_code_invalid_for_broken_generated_code() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id="u1", session_id="s1")
    spec = _complete_spec(
        "class BrokenStrategy(Strategy):\n    def on_start(self)\n"
    )

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ):
        result = await tool.execute({"description": "Build a broken strategy"}, context)

    assert result.success is True
    assert result.data["status"] == "code_invalid"
    assert "validation_error" in result.data
    assert "strategy_code" not in result.data


@pytest.mark.asyncio
async def test_generate_strategy_tool_returns_autofixed_validated_when_loop_recovers() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id=str(uuid4()), session_id=str(uuid4()))
    spec = _complete_spec()
    saved = SimpleNamespace(id=uuid4())
    loop_result = SimpleNamespace(
        success=True,
        completed_reason="backtest_has_trades",
        final_total_trades=2,
        final_strategy_id=saved.id,
        final_proposal_id=None,
    )

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ), patch(
        "bitget_agent.services.trading.strategy_service.StrategyService",
        return_value=SimpleNamespace(create_from_spec=AsyncMock(return_value=saved)),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.BacktestRunner",
        return_value=SimpleNamespace(
            run=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": str(uuid4()),
                    "total_trades": 0,
                    "return_pct": 0.0,
                }
            )
        ),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.build_strategy_chat_backtest_loop_service",
        return_value=SimpleNamespace(
            run_strategy_autofix_until_trades=AsyncMock(return_value=loop_result)
        ),
    ):
        result = await tool.execute({"description": "Build a mean reversion strategy"}, context)

    assert result.success is True
    assert result.data["status"] == "autofixed_validated"
    assert result.data["backtest"]["total_trades"] == 0
    assert result.data["autofix"]["final_total_trades"] == 2


@pytest.mark.asyncio
async def test_generate_strategy_tool_emits_progress_updates_during_long_flow() -> None:
    tool = GenerateStrategyTool()
    context = ToolContext(user_id=str(uuid4()), session_id=str(uuid4()))
    spec = _complete_spec()
    saved = SimpleNamespace(id=uuid4())
    progress_events: list[dict[str, object]] = []

    with patch(
        "bitget_agent.tools.trading.generate_strategy.StrategyGenerator",
        return_value=SimpleNamespace(generate_llm=AsyncMock(return_value=spec)),
    ), patch(
        "bitget_agent.services.trading.strategy_service.StrategyService",
        return_value=SimpleNamespace(
            create_from_spec=AsyncMock(return_value=saved),
            bind_chat_session=AsyncMock(return_value=saved),
        ),
    ), patch(
        "bitget_agent.tools.trading.generate_strategy.BacktestRunner",
        return_value=SimpleNamespace(
            run=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": str(uuid4()),
                    "total_trades": 1,
                    "return_pct": 1.2,
                }
            )
        ),
    ):
        result = await tool.run(
            {"description": "Build a mean reversion strategy"},
            context,
            on_progress=progress_events.append,
        )

    assert result.success is True
    labels = [str(event.get("label")) for event in progress_events if event.get("label")]
    assert "Generating strategy code" in labels
    assert "Validating generated code" in labels
    assert "Saving strategy" in labels
    assert "Running validation backtest" in labels
