"""Tests for the Chat API v1 services-layer upgrade.

Verifies that all chat endpoints delegate to ``ChatService`` and that the
shared agent-stream helpers work correctly — fully mocked, no DB or LLM.
"""

from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio

from bitget_agent.api.v1.chat import (
    SessionUpdateRequest,
    _format_frontend_event,
    _format_openai_chunk,
    _merge_extension_patch_json,
    _merge_stream_thinking_for_persist,
    _materialize_strategy_chat_actions,
    _parse_strategy_chat_response,
    _run_agent_stream,
    _run_strategy_autofix_for_chat,
    _run_strategy_backtest_or_autofix_for_chat,
)
from bitget_agent.services.chat.service import ChatService
from bitget_agent.services.database.models.message import (
    ChatSession,
    Message,
    MessageRead,
    MessageRole,
    MessageStatus,
    SessionRead,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_session(user_id: UUID | None = None, **kw: Any) -> ChatSession:
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "user_id": user_id or uuid4(),
        "name": "test",
        "is_active": True,
        "message_count": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    defaults.update(kw)
    return ChatSession(**defaults)


def _fake_message(session_id: UUID, **kw: Any) -> Message:
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "session_id": session_id,
        "role": MessageRole.USER,
        "content": "hello",
        "status": MessageStatus.COMPLETED,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    defaults.update(kw)
    return Message(**defaults)


def _mock_chat_service() -> MagicMock:
    svc = MagicMock(spec=ChatService)
    svc.create_session = AsyncMock()
    svc.get_session = AsyncMock()
    svc.list_sessions = AsyncMock()
    svc.delete_session = AsyncMock()
    svc.update_session = AsyncMock()
    svc.add_message = AsyncMock()
    svc.get_messages_paginated = AsyncMock()
    svc.get_history = AsyncMock()
    return svc


async def _collect_eventsource_chunks(response: Any) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    async for item in response.body_iterator:
        chunks.append(item)
    return chunks


@pytest.mark.asyncio
async def test_run_strategy_backtest_or_autofix_emits_progress_events() -> None:
    progress_events: list[dict[str, Any]] = []
    loop_service = MagicMock()
    loop_service.run_strategy_autofix_until_trades = AsyncMock(
        return_value=SimpleNamespace(
            success=True,
            completed_reason="backtest_has_trades",
            iterations=[
                SimpleNamespace(round_index=1, backtest_status="completed", total_trades=0, llm_dialogue=None),
                SimpleNamespace(round_index=2, backtest_status="completed", total_trades=1, llm_dialogue=None),
            ],
            final_total_trades=1,
            final_strategy_id=uuid4(),
            final_proposal_id=uuid4(),
        )
    )

    async def emit_progress(**payload: Any) -> None:
        progress_events.append(payload)

    with patch(
        "bitget_agent.api.v1.chat._run_strategy_backtest_for_chat",
        new=AsyncMock(
            return_value={
                "status": "completed",
                "record_id": "r-0",
                "metrics": {"total_trades": 0, "return_pct": 0.0},
            }
        ),
    ), patch(
        "bitget_agent.services.trading.strategy_chat_backtest_loop_service.build_strategy_chat_backtest_loop_service",
        return_value=loop_service,
    ):
        content, _thinking = await _run_strategy_backtest_or_autofix_for_chat(
            session_id=uuid4(),
            user_id=uuid4(),
            user_request="回测一下",
            emit_progress=emit_progress,
        )

    assert "## Strategy Autofix Report" in content
    assert [event["task_id"] for event in progress_events] == [
        "strategy_initial_backtest",
        "strategy_initial_backtest",
        "strategy_autofix",
        "strategy_autofix",
    ]
    assert progress_events[0]["status"] == "in_progress"
    assert progress_events[-1]["status"] == "completed"


@pytest.mark.asyncio
async def test_run_strategy_autofix_for_chat_emits_progress_events() -> None:
    progress_events: list[dict[str, Any]] = []
    loop_service = MagicMock()
    loop_service.run_strategy_autofix_until_trades = AsyncMock(
        return_value=SimpleNamespace(
            success=True,
            completed_reason="backtest_has_trades",
            iterations=[
                SimpleNamespace(round_index=1, backtest_status="completed", total_trades=1, llm_dialogue=None),
            ],
            final_total_trades=1,
            final_strategy_id=uuid4(),
            final_proposal_id=uuid4(),
        )
    )

    async def emit_progress(**payload: Any) -> None:
        progress_events.append(payload)

    with patch(
        "bitget_agent.services.trading.strategy_chat_backtest_loop_service.build_strategy_chat_backtest_loop_service",
        return_value=loop_service,
    ):
        content, _thinking = await _run_strategy_autofix_for_chat(
            session_id=uuid4(),
            user_id=uuid4(),
            user_request="回测并继续优化",
            emit_progress=emit_progress,
        )

    assert "## Strategy Autofix Report" in content
    assert [event["status"] for event in progress_events] == ["in_progress", "completed"]


# ---------------------------------------------------------------------------
# Format helpers
# ---------------------------------------------------------------------------


class TestMergeStreamThinkingForPersist:
    def test_cumulative_replaces_without_duplication(self) -> None:
        acc = _merge_stream_thinking_for_persist(None, "hel")
        assert acc == "hel"
        acc = _merge_stream_thinking_for_persist(acc, "hello")
        assert acc == "hello"
        acc = _merge_stream_thinking_for_persist(acc, "hello world")
        assert acc == "hello world"

    def test_discrete_thoughts_append(self) -> None:
        acc = _merge_stream_thinking_for_persist(None, "plan A")
        acc = _merge_stream_thinking_for_persist(acc, "plan B")
        assert acc == "plan A\nplan B"

    def test_empty_fragment_keeps_previous(self) -> None:
        acc = _merge_stream_thinking_for_persist(None, "x")
        assert _merge_stream_thinking_for_persist(acc, "   ") == "x"


class TestFormatHelpers:
    def test_format_frontend_event(self) -> None:
        result = _format_frontend_event("content", "hello")
        assert result["event"] == "message"
        payload = json.loads(result["data"])
        assert payload["type"] == "content"
        assert payload["data"] == "hello"

    def test_strategy_chat_first_progress_events_describe_vertical_timeline(self) -> None:
        from bitget_agent.api.v1.chat import _strategy_chat_first_progress_event

        brief = _strategy_chat_first_progress_event("brief", "completed")
        build = _strategy_chat_first_progress_event("build", "in_progress", progress=40)
        ready = _strategy_chat_first_progress_event("ready", "pending")

        brief_payload = json.loads(brief["data"])
        build_payload = json.loads(build["data"])
        ready_payload = json.loads(ready["data"])

        assert brief_payload == {
            "type": "task_progress",
            "data": {
                "task_id": "strategy-chat-first-brief",
                "label": "简报：理解策略需求，准备生成上下文",
                "status": "completed",
                "order": 1,
                "progress": 100,
            },
        }
        assert build_payload["data"] == {
            "task_id": "strategy-chat-first-build",
            "label": "构建：生成 NautilusTrader 策略代码",
            "status": "in_progress",
            "order": 2,
            "progress": 40,
        }
        assert ready_payload["data"] == {
            "task_id": "strategy-chat-first-ready",
            "label": "就绪：保存策略并展示结果",
            "status": "pending",
            "order": 5,
            "progress": 0,
        }

    def test_strategy_chat_first_progress_initializes_all_stages(self) -> None:
        from bitget_agent.api.v1.chat import _strategy_chat_first_initial_progress_events

        payloads = [
            json.loads(event["data"])["data"]
            for event in _strategy_chat_first_initial_progress_events()
        ]

        assert [payload["task_id"] for payload in payloads] == [
            "strategy-chat-first-brief",
            "strategy-chat-first-build",
            "strategy-chat-first-validate",
            "strategy-chat-first-backtest",
            "strategy-chat-first-ready",
        ]
        assert [payload["status"] for payload in payloads] == [
            "in_progress",
            "pending",
            "pending",
            "pending",
            "pending",
        ]
        assert [payload["order"] for payload in payloads] == [1, 2, 3, 4, 5]

    def test_strip_strategy_chat_first_content_removes_generated_code(self) -> None:
        from bitget_agent.api.v1.chat import _strip_strategy_chat_first_content

        raw = (
            "这个策略使用均线突破和回撤控制。\n\n"
            "```python\n"
            "from nautilus_trader.config import StrategyConfig\n"
            "from nautilus_trader.trading.strategy import Strategy\n"
            "class DemoConfig(StrategyConfig, frozen=True):\n"
            "    pass\n"
            "class DemoStrategy(Strategy):\n"
            "    def on_bar(self, bar):\n"
            "        pass\n"
            "```\n\n"
            "可以直接回测。"
        )

        cleaned = _strip_strategy_chat_first_content(raw)

        assert cleaned == "这个策略使用均线突破和回撤控制。\n\n可以直接回测。"
        assert "```" not in cleaned
        assert "nautilus_trader" not in cleaned

    def test_strip_strategy_chat_first_content_removes_bare_strategy_code(self) -> None:
        from bitget_agent.api.v1.chat import _strip_strategy_chat_first_content

        raw = (
            "下面是完整策略代码：\n\n"
            "from collections import deque\n"
            "from nautilus_trader.config import StrategyConfig\n"
            "from nautilus_trader.trading.strategy import Strategy\n\n"
            "class EnhancedTurtleConfig(StrategyConfig, frozen=True):\n"
            "    instrument_id: str = \"BTCUSDT-PERP.BITGET\"\n\n"
            "class EnhancedTurtleStrategy(Strategy):\n"
            "    def on_bar(self, bar):\n"
            "        pass\n\n"
            "回测完成后可以查看报告。"
        )

        cleaned = _strip_strategy_chat_first_content(raw)

        assert cleaned == "下面是完整策略代码：\n\n回测完成后可以查看报告。"
        assert "from nautilus_trader" not in cleaned
        assert "class EnhancedTurtleStrategy" not in cleaned

    def test_build_strategy_chat_first_summary_describes_backtest_without_code(self) -> None:
        from bitget_agent.api.v1.chat import _build_strategy_chat_first_summary

        summary = _build_strategy_chat_first_summary(
            {
                "status": "completed",
                "total_trades": 3,
                "return_pct": 1.25,
            },
            had_autofix=True,
        )

        assert summary == "策略已生成并完成自动修正和回测：3 笔交易，收益 1.25%。"
        assert "```" not in summary

    def test_format_openai_chunk(self) -> None:
        result = _format_openai_chunk("cid-1", 1234, "gpt-4", {"content": "hi"})
        assert result["event"] == "message"
        payload = json.loads(result["data"])
        assert payload["id"] == "cid-1"
        assert payload["object"] == "chat.completion.chunk"
        assert payload["choices"][0]["delta"]["content"] == "hi"
        assert payload["choices"][0]["finish_reason"] is None

    def test_format_openai_chunk_with_finish(self) -> None:
        result = _format_openai_chunk("cid-1", 1234, "gpt-4", {}, finish_reason="stop")
        payload = json.loads(result["data"])
        assert payload["choices"][0]["finish_reason"] == "stop"

    def test_parse_strategy_chat_response_extracts_structured_actions(self) -> None:
        clean, desc_update, proposal = _parse_strategy_chat_response(
            "I updated the plan.\n\n"
            "<strategy_description_update>\n"
            "<title>EMA Breakout Plus</title>\n"
            "<description>Use EMA breakout with ATR confirmation.</description>\n"
            "</strategy_description_update>\n\n"
            "<strategy_code_proposal>\n"
            "<title>ATR Filter Upgrade</title>\n"
            "<summary>Add ATR volatility gating.</summary>\n"
            "<code>\nclass AtrStrategy: pass\n</code>\n"
            "</strategy_code_proposal>"
        )

        assert clean == "I updated the plan."
        assert desc_update == {
            "title": "EMA Breakout Plus",
            "description": "Use EMA breakout with ATR confirmation.",
        }
        assert proposal == {
            "title": "ATR Filter Upgrade",
            "summary": "Add ATR volatility gating.",
            "proposed_code": "class AtrStrategy: pass",
        }

    def test_parse_strategy_chat_response_accepts_proposal_without_code_wrapper(self) -> None:
        clean, _desc_update, proposal = _parse_strategy_chat_response(
            "I updated the code.\n\n"
            "<strategy_code_proposal>\n"
            "<title>Fallback Format</title>\n"
            "<summary>Model skipped code tag.</summary>\n"
            "class AtrStrategy:\n"
            "    pass\n"
            "</strategy_code_proposal>"
        )

        assert clean == "I updated the code."
        assert proposal == {
            "title": "Fallback Format",
            "summary": "Model skipped code tag.",
            "proposed_code": "class AtrStrategy:\n    pass",
        }

    def test_render_strategy_autofix_summary_includes_execution_warning(self) -> None:
        from bitget_agent.api.v1.chat import _render_strategy_autofix_summary

        summary = _render_strategy_autofix_summary(
            SimpleNamespace(
                completed_reason="max_fix_iterations_reached",
                final_total_trades=0,
                iterations=[
                    SimpleNamespace(
                        round_index=1,
                        backtest_status="completed",
                        total_trades=0,
                        record_id="r-1",
                        error=None,
                        execution_mode="strategy_code_fallback",
                        execution_warning="NautilusTrader execution failed: demo",
                        proposal_summary="fix runtime issue",
                    )
                ],
            )
        )

        assert "Execution Mode: strategy_code_fallback" in summary
        assert "Execution Warning: NautilusTrader execution failed: demo" in summary

    def test_merge_extension_patch_json_merges_with_existing_payload(self) -> None:
        merged = _merge_extension_patch_json(
            json.dumps({"thinking": "plan"}, ensure_ascii=False),
            {"strategy_code_proposal": {"proposal_id": "p-1"}},
        )

        assert json.loads(merged or "{}") == {
            "thinking": "plan",
            "strategy_code_proposal": {"proposal_id": "p-1"},
        }

    @pytest.mark.asyncio
    async def test_materialize_strategy_chat_actions_returns_structured_patch(self) -> None:
        strategy_id = uuid4()
        proposal_id = uuid4()
        service = MagicMock()
        service.apply_strategy_description_update = AsyncMock(
            return_value=SimpleNamespace(
                id=strategy_id,
                title="EMA Breakout Plus",
                description="Use EMA breakout with ATR confirmation.",
                updated_at=datetime(2026, 6, 10, 12, 0, 0),
            )
        )
        service.create_strategy_code_proposal_for_chat = AsyncMock(
            return_value=SimpleNamespace(
                id=proposal_id,
                strategy_id=strategy_id,
                chat_session_id=uuid4(),
                title="ATR Filter Upgrade",
                summary="Add ATR volatility gating.",
                proposed_code="class AtrStrategy: pass",
                status="pending",
            )
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=service,
        ):
            clean, patch_payload = await _materialize_strategy_chat_actions(
                uuid4(),
                uuid4(),
                "Plan updated.\n"
                "<strategy_description_update><description>Use EMA breakout with ATR confirmation.</description></strategy_description_update>\n"
                "<strategy_code_proposal><title>ATR Filter Upgrade</title><summary>Add ATR volatility gating.</summary><code>class AtrStrategy: pass</code></strategy_code_proposal>",
            )

        assert clean == "Plan updated."
        assert patch_payload is not None
        assert patch_payload["strategy_description_update"]["strategy_id"] == str(
            strategy_id
        )
        assert (
            patch_payload["strategy_code_proposal"]["proposal_id"] == str(proposal_id)
        )


# ---------------------------------------------------------------------------
# Agent stream helper
# ---------------------------------------------------------------------------


class TestRunAgentStream:
    @pytest.mark.asyncio
    async def test_token_events_accumulate(self) -> None:
        events = [
            MagicMock(type="token", data={"token": "Hello"}),
            MagicMock(type="token", data={"token": " world"}),
            MagicMock(type="complete", data={"text": "Hello world"}),
        ]

        async def _fake_stream(*a: Any, **kw: Any):
            for e in events:
                yield e

        agent = MagicMock()
        agent.run_stream = _fake_stream

        collected = []
        async for etype, edata, acc in _run_agent_stream(agent, "msg", uuid4(), uuid4()):
            collected.append((etype, acc))

        assert collected[0] == ("token", "Hello")
        assert collected[1] == ("token", "Hello world")
        assert collected[2] == ("complete", "Hello world")

    @pytest.mark.asyncio
    async def test_error_event_forwarded(self) -> None:
        events = [MagicMock(type="error", data={"error": "boom"})]

        async def _fake_stream(*a: Any, **kw: Any):
            for e in events:
                yield e

        agent = MagicMock()
        agent.run_stream = _fake_stream

        collected = []
        async for etype, edata, acc in _run_agent_stream(agent, "msg", uuid4(), uuid4()):
            collected.append((etype, edata))

        assert collected[0] == ("error", {"error": "boom"})

    @pytest.mark.asyncio
    async def test_thinking_and_tool_events(self) -> None:
        events = [
            MagicMock(type="thinking", data={"thought": "hmm"}),
            MagicMock(type="tool_call", data={"tool": "search", "args": {}}),
            MagicMock(type="tool_result", data={"result": "found"}),
        ]

        async def _fake_stream(*a: Any, **kw: Any):
            for e in events:
                yield e

        agent = MagicMock()
        agent.run_stream = _fake_stream

        types = []
        async for etype, edata, acc in _run_agent_stream(agent, "msg", uuid4(), uuid4()):
            types.append(etype)

        assert types == ["thinking", "tool_call", "tool_result"]


# ---------------------------------------------------------------------------
# ChatService delegation (endpoint-level, mocked)
# ---------------------------------------------------------------------------


class TestSessionEndpointsDelegation:
    """Verify endpoints call the right ChatService methods."""

    @pytest.mark.asyncio
    async def test_create_session_delegates(self) -> None:
        from bitget_agent.api.v1.chat import create_session
        from bitget_agent.services.database.models.message import SessionCreate

        svc = _mock_chat_service()
        uid = uuid4()
        fake = _fake_session(uid)
        svc.create_session.return_value = fake

        result = await create_session(SessionCreate(name="My Chat"), uid, svc)
        svc.create_session.assert_awaited_once()
        call_kw = svc.create_session.call_args
        assert call_kw[0][0] == uid

    @pytest.mark.asyncio
    async def test_get_session_delegates(self) -> None:
        from bitget_agent.api.v1.chat import get_session

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        fake = _fake_session(uid, id=sid)
        svc.get_session.return_value = fake

        result = await get_session(sid, uid, svc)
        svc.get_session.assert_awaited_once_with(sid, user_id=uid)

    @pytest.mark.asyncio
    async def test_get_session_not_found_raises(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import get_session

        svc = _mock_chat_service()
        svc.get_session.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await get_session(uuid4(), uuid4(), svc)
        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_session_delegates(self) -> None:
        from bitget_agent.api.v1.chat import delete_session

        svc = _mock_chat_service()
        svc.delete_session.return_value = True

        uid = uuid4()
        sid = uuid4()
        await delete_session(sid, uid, svc)
        svc.delete_session.assert_awaited_once_with(sid, uid, soft=False)

    @pytest.mark.asyncio
    async def test_delete_session_not_found_raises(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import delete_session

        svc = _mock_chat_service()
        svc.delete_session.return_value = False

        with pytest.raises(HTTPException) as exc_info:
            await delete_session(uuid4(), uuid4(), svc)
        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_update_session_delegates(self) -> None:
        from bitget_agent.api.v1.chat import update_session
        from bitget_agent.services.database.models.message import chat_session_to_read

        svc = _mock_chat_service()
        svc.sanitize_metadata_patch = AsyncMock()
        svc.merge_session_metadata = AsyncMock()
        uid = uuid4()
        sid = uuid4()
        fake = _fake_session(uid, id=sid, name="Updated")
        svc.get_session.return_value = fake
        svc.update_session.return_value = fake

        body = SessionUpdateRequest(name="Updated")
        result = await update_session(sid, body, uid, svc)
        svc.update_session.assert_awaited_once_with(sid, uid, name="Updated", is_active=None)
        assert result == chat_session_to_read(fake)
        assert svc.get_session.await_count == 2

    @pytest.mark.asyncio
    async def test_update_session_not_found_raises(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import update_session

        svc = _mock_chat_service()
        svc.get_session.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await update_session(uuid4(), SessionUpdateRequest(name="x"), uuid4(), svc)
        assert exc_info.value.status_code == 404


class TestMessageEndpointsDelegation:
    @pytest.mark.asyncio
    async def test_get_messages_delegates(self) -> None:
        from bitget_agent.api.v1.chat import get_session_messages

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        fake_session = _fake_session(uid, id=sid)
        svc.get_session.return_value = fake_session

        fake_msg = _fake_message(sid)
        svc.get_messages_paginated.return_value = (
            [MessageRead.model_validate(fake_msg)],
            1,
        )

        result = await get_session_messages(sid, uid, svc, page=1, page_size=50)
        svc.get_session.assert_awaited_once_with(sid, user_id=uid)
        svc.get_messages_paginated.assert_awaited_once()
        assert result.total == 1

    @pytest.mark.asyncio
    async def test_get_messages_session_not_found(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import get_session_messages

        svc = _mock_chat_service()
        svc.get_session.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await get_session_messages(uuid4(), uuid4(), svc)
        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_send_message_inactive_session(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import send_message, SendMessageRequest

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        inactive = _fake_session(uid, id=sid, is_active=False)
        svc.get_session.return_value = inactive

        mock_db = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await send_message(
                sid, SendMessageRequest(content="hi"), uid, svc, mock_db,
            )
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_send_message_augments_agent_input_with_strategy_context(self) -> None:
        from types import SimpleNamespace

        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(sid, role=MessageRole.USER, content="Refine entries")
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="Updated strategy",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        agent = MagicMock()
        agent.run = AsyncMock(return_value=SimpleNamespace(text="Updated strategy"))

        with patch(
            "bitget_agent.api.v1.chat._build_strategy_augmented_message",
            new=AsyncMock(return_value="[STRATEGY CHAT CONTEXT]\nBase code\n\nRefine entries"),
        ), patch(
            "bitget_agent.api.v1.chat.build_agent_controller",
            return_value=agent,
        ), patch(
            "bitget_agent.api.v1.chat._resolve_knowledge_message_paths",
            new=AsyncMock(return_value=[]),
        ), patch(
            "bitget_agent.api.v1.chat._authorized_root_paths_for_session",
            new=AsyncMock(return_value=[]),
        ):
            result = await send_message(
                sid,
                SendMessageRequest(content="Refine entries", stream=False),
                uid,
                svc,
                mock_db,
            )

        first_add = svc.add_message.await_args_list[0]
        assert first_add.args[0] == sid
        assert first_add.args[2] == "Refine entries"
        agent.run.assert_awaited_once()
        assert agent.run.await_args.args[0] == (
            "[STRATEGY CHAT CONTEXT]\nBase code\n\nRefine entries"
        )

    @pytest.mark.asyncio
    async def test_send_message_persists_strategy_code_proposal_extensions(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(sid, role=MessageRole.USER, content="Tighten exits")
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="I prepared a proposal.",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        agent = MagicMock()
        agent.run = AsyncMock(return_value=SimpleNamespace(text="proposal body"))

        with patch(
            "bitget_agent.api.v1.chat._build_strategy_augmented_message",
            new=AsyncMock(return_value="strategy context\n\nTighten exits"),
        ), patch(
            "bitget_agent.api.v1.chat._materialize_strategy_chat_actions",
            new=AsyncMock(
                return_value=(
                    "I prepared a proposal.",
                    {
                        "strategy_code_proposal": {
                            "proposal_id": "proposal-1",
                            "strategy_id": "strategy-1",
                            "proposed_code": "class DemoStrategy: pass",
                            "status": "pending",
                        }
                    },
                )
            ),
        ), patch(
            "bitget_agent.api.v1.chat.build_agent_controller",
            return_value=agent,
        ), patch(
            "bitget_agent.api.v1.chat._resolve_knowledge_message_paths",
            new=AsyncMock(return_value=[]),
        ), patch(
            "bitget_agent.api.v1.chat._authorized_root_paths_for_session",
            new=AsyncMock(return_value=[]),
        ):
            await send_message(
                sid,
                SendMessageRequest(content="Tighten exits", stream=False),
                uid,
                svc,
                mock_db,
            )

        second_add = svc.add_message.await_args_list[1]
        assert json.loads(second_add.kwargs["extensions"]) == {
            "strategy_code_proposal": {
                "proposal_id": "proposal-1",
                "strategy_id": "strategy-1",
                "proposed_code": "class DemoStrategy: pass",
                "status": "pending",
            }
        }

    @pytest.mark.asyncio
    async def test_send_message_auto_backtest_only_short_circuits_for_strategy_sessions(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="如果没交易就改代码继续测",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="normal reply",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        agent = MagicMock()
        agent.run = AsyncMock(return_value=SimpleNamespace(text="normal reply"))
        loop_service = MagicMock()
        loop_service.run_strategy_autofix_until_trades = AsyncMock()
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(return_value=None)

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.api.v1.chat.build_strategy_chat_backtest_loop_service",
            return_value=loop_service,
            create=True,
        ), patch(
            "bitget_agent.api.v1.chat._build_strategy_augmented_message",
            new=AsyncMock(return_value="如果没交易就改代码继续测"),
        ), patch(
            "bitget_agent.api.v1.chat.build_agent_controller",
            return_value=agent,
        ), patch(
            "bitget_agent.api.v1.chat._resolve_knowledge_message_paths",
            new=AsyncMock(return_value=[]),
        ), patch(
            "bitget_agent.api.v1.chat._authorized_root_paths_for_session",
            new=AsyncMock(return_value=[]),
        ):
            await send_message(
                sid,
                SendMessageRequest(content="如果没交易就改代码继续测", stream=False),
                uid,
                svc,
                mock_db,
            )

        loop_service.run_strategy_autofix_until_trades.assert_not_awaited()
        agent.run.assert_awaited_once()
        assert svc.add_message.await_count == 2

    @pytest.mark.asyncio
    async def test_send_message_auto_backtest_persists_user_turn_before_loop(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="帮我回测并优化到有结果",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="autofix summary",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        loop_service = MagicMock()
        loop_service.run_strategy_autofix_until_trades = AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                completed_reason="backtest_has_trades",
                iterations=[],
                final_total_trades=1,
                final_strategy_id=uuid4(),
                final_proposal_id=None,
            )
        )
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.services.trading.strategy_chat_backtest_loop_service.build_strategy_chat_backtest_loop_service",
            return_value=loop_service,
        ):
            await send_message(
                sid,
                SendMessageRequest(content="帮我回测并优化到有结果", stream=False),
                uid,
                svc,
                mock_db,
            )

        first_add = svc.add_message.await_args_list[0]
        second_add = svc.add_message.await_args_list[1]
        assert first_add.args[0] == sid
        assert first_add.args[1] == MessageRole.USER
        assert first_add.args[2] == "帮我回测并优化到有结果"
        assert second_add.args[1] == MessageRole.ASSISTANT
        loop_service.run_strategy_autofix_until_trades.assert_awaited_once_with(
            chat_session_id=sid,
            user_id=uid,
            user_request="帮我回测并优化到有结果",
        )

    @pytest.mark.asyncio
    async def test_send_message_strategy_backtest_short_circuits_to_saved_strategy_runner(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        strategy_id = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="回测一下这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="backtest summary",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )
        strategy_chat_service._get_accessible_strategy_for_chat_session = AsyncMock(
            return_value=SimpleNamespace(id=strategy_id, title="BTC Demo")
        )
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value={
                "status": "completed",
                "record_id": "r-1",
                "metrics": {
                    "total_trades": 2,
                    "return_pct": 12.34,
                    "max_drawdown_pct": 3.21,
                },
            }
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.services.trading.backtest_runner.BacktestRunner",
            return_value=runner,
        ):
            await send_message(
                sid,
                SendMessageRequest(content="回测一下这个策略", stream=False),
                uid,
                svc,
                mock_db,
            )

        runner.run.assert_awaited_once_with(
            strategy_id=str(strategy_id),
            symbol="BTC/USDT",
            timeframe="1d",
            start_date="",
            end_date="",
            initial_capital=10000.0,
            trade_size="0.01",
        )
        second_add = svc.add_message.await_args_list[1]
        assert second_add.args[1] == MessageRole.ASSISTANT
        assert "## Backtest Report" in second_add.args[2]
        assert "Total Trades: 2" in second_add.args[2]
        assert "Return: 12.34%" in second_add.args[2]

    @pytest.mark.asyncio
    async def test_send_message_strategy_backtest_escalates_to_autofix_when_no_trades(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="回测一下这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="autofix summary",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        loop_service = MagicMock()
        loop_service.run_strategy_autofix_until_trades = AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                completed_reason="backtest_has_trades",
                iterations=[
                    SimpleNamespace(
                        round_index=1,
                        backtest_status="completed",
                        total_trades=0,
                        error=None,
                        proposal_summary="loosen breakout gate",
                        llm_dialogue="## Autofix Round 1\n\n### LLM Response 1\nTry looser breakout rules.",
                    ),
                    SimpleNamespace(
                        round_index=2,
                        backtest_status="completed",
                        total_trades=1,
                        error=None,
                        proposal_summary=None,
                        llm_dialogue=None,
                    ),
                ],
                final_total_trades=1,
                final_strategy_id=uuid4(),
                final_proposal_id=uuid4(),
            )
        )
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.api.v1.chat._run_strategy_backtest_for_chat",
            new=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": "r-0",
                    "metrics": {"total_trades": 0, "return_pct": 0.0},
                }
            ),
        ), patch(
            "bitget_agent.services.trading.strategy_chat_backtest_loop_service.build_strategy_chat_backtest_loop_service",
            return_value=loop_service,
        ):
            await send_message(
                sid,
                SendMessageRequest(content="回测一下这个策略", stream=False),
                uid,
                svc,
                mock_db,
            )

        loop_service.run_strategy_autofix_until_trades.assert_awaited_once_with(
            chat_session_id=sid,
            user_id=uid,
            user_request="回测一下这个策略",
            initial_backtest_result={
                "status": "completed",
                "record_id": "r-0",
                "metrics": {"total_trades": 0, "return_pct": 0.0},
            },
        )
        second_add = svc.add_message.await_args_list[1]
        assert "## Strategy Autofix Report" in second_add.args[2]
        assert "**Step 1: Backtest Result**" in second_add.args[2]
        assert "**Step 2: Autofix Analysis**" in second_add.args[2]
        assert "**Step 3: Updated Backtest Result**" in second_add.args[2]
        assert "Final Total Trades: 1" in second_add.args[2]
        assert "thinking" in (second_add.kwargs.get("extensions") or "")

    @pytest.mark.asyncio
    async def test_send_message_strategy_backtest_short_circuit_skips_agent_run(self) -> None:
        from bitget_agent.api.v1.chat import SendMessageRequest, send_message

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        active = _fake_session(uid, id=sid, is_active=True)
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="帮我回测这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="backtest summary",
        )
        svc.get_session.return_value = active
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )
        strategy_chat_service._get_accessible_strategy_for_chat_session = AsyncMock(
            return_value=SimpleNamespace(id=uuid4(), title="BTC Demo")
        )
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value={"status": "failed", "error": "boom", "metrics": {"total_trades": 0}}
        )
        agent = MagicMock()
        agent.run = AsyncMock()

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.services.trading.backtest_runner.BacktestRunner",
            return_value=runner,
        ), patch(
            "bitget_agent.api.v1.chat.build_agent_controller",
            return_value=agent,
        ):
            await send_message(
                sid,
                SendMessageRequest(content="帮我回测这个策略", stream=False),
                uid,
                svc,
                mock_db,
            )

        agent.run.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_chat_stream_strategy_backtest_short_circuits_to_saved_strategy_runner(self) -> None:
        from bitget_agent.api.v1.chat import chat_stream_endpoint

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="回测一下这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="backtest summary",
        )
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        strategy_id = uuid4()
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )
        strategy_chat_service._get_accessible_strategy_for_chat_session = AsyncMock(
            return_value=SimpleNamespace(id=strategy_id, title="BTC Demo")
        )
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value={
                "status": "completed",
                "record_id": "r-2",
                "metrics": {"total_trades": 1, "return_pct": 8.8, "max_drawdown_pct": 2.2},
            }
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.services.trading.backtest_runner.BacktestRunner",
            return_value=runner,
        ):
            response = await chat_stream_endpoint(
                user_id=uid,
                chat_svc=svc,
                db=mock_db,
                message="回测一下这个策略",
                session_id=str(sid),
                files=[],
                history=None,
                folder_id=None,
                file_ids=None,
                tool_replies=None,
                project_folder_id=None,
                model_mode=None,
                model_provider=None,
                model_name=None,
            )
            chunks = await _collect_eventsource_chunks(response)

        runner.run.assert_awaited_once_with(
            strategy_id=str(strategy_id),
            symbol="BTC/USDT",
            timeframe="1d",
            start_date="",
            end_date="",
            initial_capital=10000.0,
            trade_size="0.01",
        )
        content_payloads = [
            json.loads(c["data"]) for c in chunks
            if isinstance(c, dict) and c.get("event") == "message" and c.get("data") != "[DONE]"
        ]
        assert any(
            p.get("type") == "content" and "Total Trades: 1" in str(p.get("data"))
            for p in content_payloads
        )
        assert any(p.get("type") == "task_progress" for p in content_payloads)
        assert any(p.get("type") == "message_ids" for p in content_payloads)

    @pytest.mark.asyncio
    async def test_chat_stream_strategy_backtest_escalates_to_autofix_when_no_trades(self) -> None:
        from bitget_agent.api.v1.chat import chat_stream_endpoint

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="帮我回测这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="autofix summary",
        )
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        loop_service = MagicMock()
        loop_service.run_strategy_autofix_until_trades = AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                completed_reason="backtest_has_trades",
                iterations=[
                    SimpleNamespace(
                        round_index=1,
                        backtest_status="completed",
                        total_trades=0,
                        error=None,
                        proposal_summary="relax entry filter",
                        llm_dialogue="## Autofix Round 1\n\n### LLM Response 1\nRelax the entry filter.",
                    ),
                    SimpleNamespace(
                        round_index=2,
                        backtest_status="completed",
                        total_trades=1,
                        error=None,
                        proposal_summary=None,
                        llm_dialogue=None,
                    ),
                ],
                final_total_trades=1,
                final_strategy_id=uuid4(),
                final_proposal_id=uuid4(),
            )
        )
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.api.v1.chat._run_strategy_backtest_for_chat",
            new=AsyncMock(
                return_value={
                    "status": "completed",
                    "record_id": "r-0",
                    "metrics": {"total_trades": 0, "return_pct": 0.0},
                }
            ),
        ), patch(
            "bitget_agent.services.trading.strategy_chat_backtest_loop_service.build_strategy_chat_backtest_loop_service",
            return_value=loop_service,
        ):
            response = await chat_stream_endpoint(
                user_id=uid,
                chat_svc=svc,
                db=mock_db,
                message="帮我回测这个策略",
                session_id=str(sid),
                files=[],
                history=None,
                folder_id=None,
                file_ids=None,
                tool_replies=None,
                project_folder_id=None,
                model_mode=None,
                model_provider=None,
                model_name=None,
            )
            chunks = await _collect_eventsource_chunks(response)

        loop_service.run_strategy_autofix_until_trades.assert_awaited_once_with(
            chat_session_id=sid,
            user_id=uid,
            user_request="帮我回测这个策略",
            initial_backtest_result={
                "status": "completed",
                "record_id": "r-0",
                "metrics": {"total_trades": 0, "return_pct": 0.0},
            },
        )
        content_payloads = [
            json.loads(c["data"]) for c in chunks
            if isinstance(c, dict) and c.get("event") == "message" and c.get("data") != "[DONE]"
        ]
        assert any(
            p.get("type") == "thinking" and "Autofix Round 1" in str(p.get("data"))
            for p in content_payloads
        )
        assert any(
            p.get("type") == "content" and "Final Total Trades: 1" in str(p.get("data"))
            for p in content_payloads
        )
        assert any(p.get("type") == "task_progress" for p in content_payloads)

    @pytest.mark.asyncio
    async def test_chat_stream_strategy_backtest_short_circuit_skips_agent_run(self) -> None:
        from bitget_agent.api.v1.chat import chat_stream_endpoint

        svc = _mock_chat_service()
        uid = uuid4()
        sid = uuid4()
        user_row = _fake_message(
            sid,
            role=MessageRole.USER,
            content="帮我回测这个策略",
        )
        assistant_row = _fake_message(
            sid,
            role=MessageRole.ASSISTANT,
            content="backtest summary",
        )
        svc.add_message.side_effect = [user_row, assistant_row]

        mock_db = MagicMock()
        strategy_chat_service = MagicMock()
        strategy_chat_service.build_strategy_chat_context = AsyncMock(
            return_value="[STRATEGY CHAT CONTEXT]\n..."
        )
        strategy_chat_service._get_accessible_strategy_for_chat_session = AsyncMock(
            return_value=SimpleNamespace(id=uuid4(), title="BTC Demo")
        )
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value={"status": "failed", "error": "boom", "metrics": {"total_trades": 0}}
        )
        agent = MagicMock()
        agent.run_stream = AsyncMock()

        with patch(
            "bitget_agent.api.v1.chat._get_strategy_chat_service_for_chat",
            return_value=strategy_chat_service,
        ), patch(
            "bitget_agent.services.trading.backtest_runner.BacktestRunner",
            return_value=runner,
        ), patch(
            "bitget_agent.api.v1.chat.build_agent_controller",
            return_value=agent,
        ):
            await chat_stream_endpoint(
                user_id=uid,
                chat_svc=svc,
                db=mock_db,
                message="帮我回测这个策略",
                session_id=str(sid),
                files=[],
                history=None,
                folder_id=None,
                file_ids=None,
                tool_replies=None,
                project_folder_id=None,
                model_mode=None,
                model_provider=None,
                model_name=None,
            )

        agent.run_stream.assert_not_awaited()


class TestCompletionEndpointDelegation:
    @pytest.mark.asyncio
    async def test_empty_messages_raises_400(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import create_chat_completion, ChatCompletionRequest

        svc = _mock_chat_service()
        req = ChatCompletionRequest(messages=[], stream=False)
        mock_db = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await create_chat_completion(req, uuid4(), svc, mock_db)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_creates_session_when_missing(self) -> None:
        from fastapi import HTTPException
        from bitget_agent.api.v1.chat import (
            create_chat_completion,
            ChatCompletionRequest,
            ChatCompletionMessage,
        )

        svc = _mock_chat_service()
        uid = uuid4()
        fake = _fake_session(uid)
        svc.create_session.return_value = fake

        req = ChatCompletionRequest(
            messages=[ChatCompletionMessage(role=MessageRole.USER, content="hi")],
            stream=False,
        )
        mock_db = MagicMock()

        with patch("bitget_agent.api.v1.chat.build_agent_controller", return_value=None):
            with pytest.raises(HTTPException) as exc_info:
                await create_chat_completion(req, uid, svc, mock_db)
            assert exc_info.value.status_code == 503

        svc.create_session.assert_awaited_once()
        svc.add_message.assert_awaited_once()


# ---------------------------------------------------------------------------
# ChatService new methods (unit level, mocked DB)
# ---------------------------------------------------------------------------


class TestChatServiceUpdateSession:
    @pytest.mark.asyncio
    async def test_returns_none_without_db(self) -> None:
        svc = ChatService.__new__(ChatService)
        svc._db = None
        svc._cache = None
        result = await svc.update_session(uuid4(), uuid4(), name="x")
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_when_not_found(self) -> None:
        mock_db = MagicMock()

        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _session():
            yield MagicMock()

        mock_db.session = _session

        svc = ChatService.__new__(ChatService)
        svc._db = mock_db
        svc._cache = None
        with patch(
            "bitget_agent.services.chat.service.load_chat_session_by_id",
            new=AsyncMock(return_value=None),
        ):
            result = await svc.update_session(uuid4(), uuid4(), name="x")
        assert result is None


class TestChatServiceGetMessagesPaginated:
    @pytest.mark.asyncio
    async def test_returns_empty_without_db(self) -> None:
        svc = ChatService.__new__(ChatService)
        svc._db = None
        svc._cache = None
        items, total = await svc.get_messages_paginated(uuid4())
        assert items == []
        assert total == 0
