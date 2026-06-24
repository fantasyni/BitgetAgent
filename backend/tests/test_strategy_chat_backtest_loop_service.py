"""Tests for StrategyChatBacktestLoopService."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest


def test_autofix_default_max_fix_iterations_is_100() -> None:
    """Default autofix retry budget should stay widened for strategy chat backtests."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=SimpleNamespace(),
        run_backtest_once=SimpleNamespace(),
        generate_fix_proposal=None,
    )

    assert loop_service._max_fix_iterations == 100


@pytest.mark.asyncio
async def test_autofix_stops_immediately_when_first_backtest_has_trades():
    """When the first backtest already has trades, return success immediately."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="EMA Cross",
        description="demo",
        strategy_code="class DemoStrategy: pass",
        user_config_json=None,
    )

    async def get_strategy(*_args, **_kwargs):
        return strategy

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
    )

    async def run_bt(**_kwargs):
        return {
            "status": "completed",
            "metrics": {"total_trades": 2},
            "record_id": str(uuid4()),
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_bt,
        generate_fix_proposal=None,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="回测并优化到至少有一笔交易",
    )

    assert result.success is True
    assert result.completed_reason == "backtest_has_trades"
    assert result.final_total_trades == 2
    assert len(result.iterations) == 1


@pytest.mark.asyncio
async def test_autofix_passes_real_session_and_user_to_fix_generator():
    """Autofix must generate proposals inside the bound strategy chat session."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="Turtle",
        description="demo",
        strategy_code="class OldStrategy: pass",
        user_config_json=None,
    )
    proposal = SimpleNamespace(
        id=uuid4(),
        strategy_id=strategy.id,
        proposed_code="class NewStrategy: pass",
        title="Loosen entry",
        summary="allow one valid setup",
        status="pending",
    )
    applied_strategy = SimpleNamespace(
        id=strategy.id,
        title=strategy.title,
        description=strategy.description,
        strategy_code=proposal.proposed_code,
        updated_at=None,
    )

    async def get_strategy(*_args, **_kwargs):
        return strategy

    async def create_proposal(**_kwargs):
        return proposal

    async def apply_proposal(**_kwargs):
        strategy.strategy_code = proposal.proposed_code
        return SimpleNamespace(strategy=applied_strategy, proposal=proposal)

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
        create_strategy_code_proposal_for_chat=create_proposal,
        apply_strategy_code_proposal=apply_proposal,
    )

    backtest_results = [
        {"status": "completed", "metrics": {"total_trades": 0}, "record_id": str(uuid4())},
        {"status": "completed", "metrics": {"total_trades": 3}, "record_id": str(uuid4())},
    ]

    backtest_calls: list[str] = []

    async def run_backtest_once(*, strategy: object):
        backtest_calls.append(getattr(strategy, "strategy_code"))
        return backtest_results.pop(0)

    captured: dict[str, object] = {}

    async def generate_fix_proposal(**kwargs):
        captured.update(kwargs)
        return {
            "title": "Loosen entry",
            "summary": "allow one valid setup",
            "proposed_code": "class NewStrategy: pass",
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_backtest_once,
        generate_fix_proposal=generate_fix_proposal,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="如果没交易就改代码继续测",
    )

    assert captured["chat_session_id"] == chat_session_id
    assert captured["user_id"] == user_id
    assert captured["strategy"] is strategy
    assert captured["strategy_code"] == "class OldStrategy: pass"
    assert result.success is True
    assert result.completed_reason == "backtest_has_trades"
    assert result.final_total_trades == 3
    assert len(result.iterations) == 2
    assert result.final_proposal_id == proposal.id
    assert backtest_calls == [
        "class OldStrategy: pass",
        "class NewStrategy: pass",
    ]


@pytest.mark.asyncio
async def test_autofix_stops_after_max_iterations_without_trades():
    """When backtest never produces trades, stop after max iterations."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="No Trades",
        description="demo",
        strategy_code="class DemoStrategy: pass",
        user_config_json=None,
    )
    proposal_counter = {"count": 0}

    async def get_strategy(*_args, **_kwargs):
        return strategy

    async def create_proposal(**_kwargs):
        proposal_counter["count"] += 1
        return SimpleNamespace(
            id=uuid4(),
            strategy_id=strategy.id,
            proposed_code=f"class Strategy{proposal_counter['count']}: pass",
            title=f"Fix {proposal_counter['count']}",
            summary="still trying",
            status="pending",
        )

    async def apply_proposal(**_kwargs):
        proposal = await create_proposal()
        strategy.strategy_code = proposal.proposed_code
        return SimpleNamespace(strategy=strategy, proposal=proposal)

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
        create_strategy_code_proposal_for_chat=create_proposal,
        apply_strategy_code_proposal=apply_proposal,
    )

    async def run_backtest_once(*, strategy: object):
        assert getattr(strategy, "strategy_code")
        return {
            "status": "completed",
            "metrics": {"total_trades": 0},
            "record_id": str(uuid4()),
        }

    async def generate_fix_proposal(**_kwargs):
        return {
            "title": "Try another entry",
            "summary": "still no trades",
            "proposed_code": "class RetryStrategy: pass",
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_backtest_once,
        generate_fix_proposal=generate_fix_proposal,
        max_fix_iterations=3,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="自动调到至少有一笔交易",
    )

    assert result.success is False
    assert result.completed_reason == "max_fix_iterations_reached"
    assert result.final_total_trades == 0
    assert len(result.iterations) == 4


@pytest.mark.asyncio
async def test_autofix_reloads_saved_strategy_before_each_backtest_round() -> None:
    """Each round should read the current saved strategy code, not a stale local copy."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="Btc",
        description="demo",
        strategy_code="class OldStrategy: pass",
        user_config_json=None,
    )

    async def get_strategy(*_args, **_kwargs):
        return strategy

    async def create_proposal(**kwargs):
        return SimpleNamespace(
            id=uuid4(),
            strategy_id=strategy.id,
            proposed_code=kwargs["proposed_code"],
            title=kwargs.get("title"),
            summary=kwargs.get("summary"),
            status="pending",
        )

    async def apply_proposal(**kwargs):
        proposal = SimpleNamespace(
            id=kwargs["proposal_id"],
            proposed_code="class ImprovedStrategy: pass",
            title="Fix entries",
            summary="tighten breakout gate",
        )
        strategy.strategy_code = proposal.proposed_code
        return SimpleNamespace(strategy=strategy, proposal=proposal)

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
        create_strategy_code_proposal_for_chat=create_proposal,
        apply_strategy_code_proposal=apply_proposal,
    )

    seen_codes: list[str] = []

    async def run_backtest_once(*, strategy: object):
        seen_codes.append(getattr(strategy, "strategy_code"))
        if len(seen_codes) == 1:
            return {
                "status": "completed",
                "metrics": {"total_trades": 0},
                "record_id": str(uuid4()),
            }
        return {
            "status": "completed",
            "metrics": {"total_trades": 1},
            "record_id": str(uuid4()),
        }

    async def generate_fix_proposal(**kwargs):
        if kwargs["round_index"] == 1:
            assert kwargs["strategy_code"] == "class OldStrategy: pass"
        return {
            "title": "Fix entries",
            "summary": "tighten breakout gate",
            "proposed_code": "class ImprovedStrategy: pass",
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_backtest_once,
        generate_fix_proposal=generate_fix_proposal,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="回测并继续优化到至少有一笔交易",
    )

    assert result.success is True
    assert seen_codes == [
        "class OldStrategy: pass",
        "class ImprovedStrategy: pass",
    ]


@pytest.mark.asyncio
async def test_autofix_reuses_initial_backtest_result_before_rerunning() -> None:
    """A caller can seed the loop with the already-produced backtest result."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="Seeded",
        description="demo",
        strategy_code="class OldStrategy: pass",
        user_config_json=None,
    )

    async def get_strategy(*_args, **_kwargs):
        return strategy

    async def create_proposal(**kwargs):
        return SimpleNamespace(
            id=uuid4(),
            strategy_id=strategy.id,
            proposed_code=kwargs["proposed_code"],
            title=kwargs.get("title"),
            summary=kwargs.get("summary"),
            status="pending",
        )

    async def apply_proposal(**_kwargs):
        strategy.strategy_code = "class ImprovedStrategy: pass"
        return SimpleNamespace(strategy=strategy, proposal=None)

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
        create_strategy_code_proposal_for_chat=create_proposal,
        apply_strategy_code_proposal=apply_proposal,
    )

    backtest_calls: list[str] = []

    async def run_backtest_once(*, strategy: object):
        backtest_calls.append(getattr(strategy, "strategy_code"))
        return {
            "status": "completed",
            "metrics": {"total_trades": 1},
            "record_id": str(uuid4()),
        }

    async def generate_fix_proposal(**_kwargs):
        return {
            "title": "Fix entries",
            "summary": "loosen threshold",
            "proposed_code": "class ImprovedStrategy: pass",
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_backtest_once,
        generate_fix_proposal=generate_fix_proposal,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="回测并继续优化",
        initial_backtest_result={
            "status": "completed",
            "metrics": {"total_trades": 0},
            "record_id": str(uuid4()),
        },
    )

    assert result.success is True
    assert result.final_total_trades == 1
    assert len(result.iterations) == 2
    assert backtest_calls == ["class ImprovedStrategy: pass"]


@pytest.mark.asyncio
async def test_autofix_uses_fast_fix_first_then_iterative_fixes() -> None:
    """Use one-shot fast fix first, then fall back to iterative fixes on later rounds."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        StrategyChatBacktestLoopService,
    )

    chat_session_id = uuid4()
    user_id = uuid4()
    strategy = SimpleNamespace(
        id=uuid4(),
        title="Hybrid",
        description="demo",
        strategy_code="class OldStrategy: pass",
        user_config_json=None,
    )

    async def get_strategy(*_args, **_kwargs):
        return strategy

    async def create_proposal(**kwargs):
        return SimpleNamespace(
            id=uuid4(),
            strategy_id=strategy.id,
            proposed_code=kwargs["proposed_code"],
            title=kwargs.get("title"),
            summary=kwargs.get("summary"),
            status="pending",
        )

    async def apply_proposal(*, proposal_id, **_kwargs):
        if not applied_codes:
            raise AssertionError("proposal must be created before apply")
        strategy.strategy_code = applied_codes[-1]
        return SimpleNamespace(
            strategy=strategy,
            proposal=SimpleNamespace(id=proposal_id, proposed_code=strategy.strategy_code),
        )

    strategy_chat_service = SimpleNamespace(
        _get_accessible_strategy_for_chat_session=get_strategy,
        create_strategy_code_proposal_for_chat=create_proposal,
        apply_strategy_code_proposal=apply_proposal,
    )

    backtest_results = [
        {"status": "completed", "metrics": {"total_trades": 0}, "record_id": str(uuid4())},
        {"status": "completed", "metrics": {"total_trades": 0}, "record_id": str(uuid4())},
        {"status": "completed", "metrics": {"total_trades": 2}, "record_id": str(uuid4())},
    ]
    applied_codes: list[str] = []
    fix_modes: list[str] = []

    async def run_backtest_once(*, strategy: object):
        assert getattr(strategy, "strategy_code")
        return backtest_results.pop(0)

    async def generate_fast_fix_proposal(**_kwargs):
        fix_modes.append("fast")
        applied_codes.append("class FastFixStrategy: pass")
        return {
            "title": "Fast fix",
            "summary": "one-shot direct rewrite",
            "proposed_code": applied_codes[-1],
        }

    async def generate_fix_proposal(**_kwargs):
        fix_modes.append("iterative")
        applied_codes.append("class IterativeFixStrategy: pass")
        return {
            "title": "Iterative fix",
            "summary": "follow-up tuning",
            "proposed_code": applied_codes[-1],
        }

    loop_service = StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=run_backtest_once,
        generate_fix_proposal=generate_fix_proposal,
        generate_fast_fix_proposal=generate_fast_fix_proposal,
    )

    result = await loop_service.run_strategy_autofix_until_trades(
        chat_session_id=chat_session_id,
        user_id=user_id,
        user_request="回测并直接改完整代码，不行再继续迭代",
    )

    assert result.success is True
    assert result.final_total_trades == 2
    assert fix_modes == ["fast", "iterative"]


def test_extract_fallback_strategy_code_from_fenced_python_block() -> None:
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        _extract_fallback_strategy_code,
    )

    response = """
Here is the updated code.

```python
class BtcConfig(StrategyConfig):
    fast_period: int = 20

class Btc(Strategy):
    def on_start(self) -> None:
        pass

    def on_bar(self, bar) -> None:
        pass
```
"""

    extracted = _extract_fallback_strategy_code(response)
    assert extracted is not None
    assert "class BtcConfig(StrategyConfig):" in extracted
    assert "class Btc(Strategy):" in extracted


@pytest.mark.asyncio
async def test_generate_fix_proposal_retries_when_first_reply_is_not_parseable() -> None:
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        _generate_fix_proposal_from_backtest,
    )

    responses = [
        SimpleNamespace(text="I will loosen the breakout gate and adjust EMA filters."),
        SimpleNamespace(
            text="""
<strategy_code_proposal>
<title>Loosen Breakout Gate</title>
<summary>Reduce the entry threshold so the strategy can produce at least one trade.</summary>
<code>
class BtcConfig(StrategyConfig):
    fast_period: int = 20

class Btc(Strategy):
    def on_start(self) -> None:
        pass

    def on_bar(self, bar) -> None:
        pass
</code>
</strategy_code_proposal>
"""
        ),
    ]

    class FakeLLM:
        async def complete(self, *_args, **_kwargs):
            item = responses.pop(0)
            return SimpleNamespace(content=item.text)

    class FakeAgent:
        def __init__(self) -> None:
            self.llm = FakeLLM()

    from unittest.mock import patch

    with patch(
        "bitget_agent.api.v1.chat_deps.build_agent_controller",
        return_value=FakeAgent(),
    ):
        proposal = await _generate_fix_proposal_from_backtest(
            chat_session_id=uuid4(),
            user_id=uuid4(),
            strategy=SimpleNamespace(id=uuid4(), title="Btc"),
            strategy_code="class OldStrategy: pass",
            backtest_result={"status": "completed", "metrics": {"total_trades": 0}},
            user_request="回测并继续优化",
            round_index=1,
        )

    assert proposal is not None
    assert proposal["title"] == "Loosen Breakout Gate"
    assert "class Btc(Strategy):" in proposal["proposed_code"]
    assert "### Backtest Diagnostics" in proposal["transcript"]
    assert "- Total Trades: 0" in proposal["transcript"]


@pytest.mark.asyncio
async def test_generate_fix_proposal_includes_execution_warning_in_transcript() -> None:
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        _generate_fix_proposal_from_backtest,
    )
    from unittest.mock import patch

    class FakeLLM:
        async def complete(self, *_args, **_kwargs):
            return SimpleNamespace(
                content="""
<strategy_code_proposal>
<title>Fix Nautilus Imports</title>
<summary>Remove unsupported imports and keep the strategy executable.</summary>
<code>
class DemoConfig(StrategyConfig):
    fast_period: int = 20
</code>
</strategy_code_proposal>
"""
            )

    class FakeAgent:
        def __init__(self) -> None:
            self.llm = FakeLLM()

    with patch(
        "bitget_agent.api.v1.chat_deps.build_agent_controller",
        return_value=FakeAgent(),
    ):
        proposal = await _generate_fix_proposal_from_backtest(
            chat_session_id=uuid4(),
            user_id=uuid4(),
            strategy=SimpleNamespace(id=uuid4(), title="Btc"),
            strategy_code="class OldStrategy: pass",
            backtest_result={
                "status": "completed",
                "metrics": {
                    "total_trades": 0,
                    "execution_mode": "strategy_code_fallback",
                    "execution_warning": "NautilusTrader execution failed: No module named 'nautilus_trader.core.data'",
                },
                "post_backtest": {
                    "main_risks": ["Low trade count (0)"],
                    "suggested_next_moves": ["Fix the import path first"],
                },
            },
            user_request="回测并继续优化",
            round_index=1,
        )

    assert proposal is not None
    assert "### Backtest Diagnostics" in proposal["transcript"]
    assert "Execution Mode: strategy_code_fallback" in proposal["transcript"]
    assert "Execution Warning: NautilusTrader execution failed: No module named 'nautilus_trader.core.data'" in proposal["transcript"]
    assert "Suggested Next Move: Fix the import path first" in proposal["transcript"]


@pytest.mark.asyncio
async def test_generate_fix_proposal_prompt_prioritizes_fixing_code_for_nautilus() -> None:
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        _generate_fix_proposal_from_backtest,
    )
    from unittest.mock import patch

    captured_prompt = {"text": ""}

    class FakeLLM:
        async def complete(self, messages, *_args, **_kwargs):
            captured_prompt["text"] = messages[-1].content
            return SimpleNamespace(
                content="""
<strategy_code_proposal>
<title>Fix Runtime</title>
<summary>Make the strategy run in NautilusTrader.</summary>
<code>
class DemoConfig(StrategyConfig):
    fast_period: int = 20
</code>
</strategy_code_proposal>
"""
            )

    class FakeAgent:
        def __init__(self) -> None:
            self.llm = FakeLLM()

    with patch(
        "bitget_agent.api.v1.chat_deps.build_agent_controller",
        return_value=FakeAgent(),
    ):
        proposal = await _generate_fix_proposal_from_backtest(
            chat_session_id=uuid4(),
            user_id=uuid4(),
            strategy=SimpleNamespace(id=uuid4(), title="Btc"),
            strategy_code="class OldStrategy: pass",
            backtest_result={"status": "completed", "metrics": {"total_trades": 0}},
            user_request="回测并继续优化",
            round_index=1,
            fix_style="fast",
        )

    assert proposal is not None
    assert "修复代码，使其能够在 NautilusTrader 正常运行，然后把代码贴上去。" in captured_prompt["text"]


@pytest.mark.asyncio
async def test_generate_fix_proposal_uses_heuristic_fallback_when_agent_unavailable() -> None:
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        _generate_fix_proposal_from_backtest,
    )
    from unittest.mock import patch

    strategy_code = """
class BtcConfig(StrategyConfig):
    fast_period: int = 0
    slow_period: int = 20
    price_threshold: float = 0.5

class Btc(Strategy):
    def on_start(self) -> None:
        pass

    def on_bar(self, bar) -> None:
        breakout_up = close > self._highest_high if self._highest_high else False
"""

    with patch(
        "bitget_agent.api.v1.chat_deps.build_agent_controller",
        return_value=None,
    ):
        proposal = await _generate_fix_proposal_from_backtest(
            chat_session_id=uuid4(),
            user_id=uuid4(),
            strategy=SimpleNamespace(id=uuid4(), title="Btc"),
            strategy_code=strategy_code,
            backtest_result={"status": "completed", "metrics": {"total_trades": 0}},
            user_request="回测并继续优化",
            round_index=1,
        )

    assert proposal is not None
    assert proposal["title"] == "Heuristic autofix round 1"
    assert "fast_period: int = 20" in proposal["proposed_code"]
    assert "slow_period: int = 60" in proposal["proposed_code"]
    assert "price_threshold: float = 0" in proposal["proposed_code"]
    assert "breakout_up = high_val >= self._highest_high" in proposal["proposed_code"]
