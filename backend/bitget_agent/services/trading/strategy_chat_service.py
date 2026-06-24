"""Service for binding a dedicated chat session to a strategy."""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import update
from sqlmodel import select

from bitget_agent.config.settings import get_settings
from bitget_agent.services.chat.service import ChatService, get_chat_service
from bitget_agent.services.database.models.strategy import Strategy
from bitget_agent.services.database.models.strategy_code_proposal import (
    StrategyCodeProposal,
)
from bitget_agent.services.database.service import DatabaseService


def _strategy_config_json(strategy_code: str | None) -> str | None:
    if not strategy_code:
        return None
    from bitget_agent.services.trading.backtest_runner import BacktestRunner

    normalized_code = BacktestRunner.normalize_strategy_code(strategy_code)
    schema = BacktestRunner.extract_strategy_config_schema(normalized_code)
    if not schema.get("strategy_config") and not schema.get("user_config_schema"):
        return None
    return json.dumps(schema, default=str)


def _load_strategy_service_class():
    """Load ``StrategyService`` without importing the trading package init."""
    module_name = "bitget_agent._strategy_service_direct"
    module = sys.modules.get(module_name)
    if module is None:
        path = Path(__file__).with_name("strategy_service.py")
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Failed to load strategy_service.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.StrategyService


@dataclass(frozen=True)
class StrategyChatSessionBinding:
    """Result of creating or reusing a dedicated strategy chat session."""

    strategy_id: UUID
    chat_session_id: UUID
    created: bool


@dataclass(frozen=True)
class StrategyCodeProposalApplyResult:
    """Result of applying a stored strategy code proposal."""

    strategy: Strategy
    proposal: StrategyCodeProposal


class StrategyChatService:
    """Get or create the dedicated chat session for a strategy."""

    def __init__(
        self,
        db: DatabaseService | None = None,
        chat_service: ChatService | None = None,
    ) -> None:
        self._db = db or DatabaseService(get_settings())
        self._chat_service = chat_service or get_chat_service()

    async def _get_accessible_strategy_for_chat_session(
        self,
        chat_session_id: UUID,
        user_id: UUID,
    ) -> Strategy | None:
        session = await self._chat_service.get_session(chat_session_id, user_id=user_id)
        if session is None:
            return None

        async with self._db.session() as db_session:
            result = await db_session.execute(
                select(Strategy).where(Strategy.chat_session_id == chat_session_id)
            )
            return result.scalar_one_or_none()

    async def build_strategy_chat_context(
        self,
        chat_session_id: UUID,
        user_id: UUID,
    ) -> str | None:
        """Build a hidden context block for chats bound to a strategy session."""
        strategy = await self._get_accessible_strategy_for_chat_session(
            chat_session_id,
            user_id,
        )
        if strategy is None:
            return None

        description = (strategy.description or "").strip() or "(none)"
        strategy_code = (strategy.strategy_code or "").strip() or "(none)"

        # Inject NT 1.227 API reference so the LLM knows the correct API
        try:
            from bitget_agent.services.trading.strategy_generator import NT_API_REFERENCE
            api_ref = NT_API_REFERENCE
        except Exception:
            api_ref = ""

        return (
            # ── MODE SHIFT: override agent personality for this turn ──
            "## MODE: NautilusTrader Strategy Developer\n"
            "You are now a NautilusTrader strategy code generator. Your ONLY job is to write\n"
            "Python strategy code. Follow these rules STRICTLY:\n"
            "- Do NOT load any skills (no load_skill).\n"
            "- Do NOT explore files or directories.\n"
            "- Do NOT search for existing code or templates.\n"
            "- Do NOT call generate_trading_strategy or any trading tools.\n"
            "- Output the strategy code DIRECTLY in your response.\n"
            "- Use a markdown fenced code block: ```python ... ```\n"
            "- Before the code, briefly explain the strategy design (2-4 sentences).\n"
            "- The code MUST follow the NautilusTrader API reference at the end of this message.\n"
            "- Make the code COMPLETE and RUNNABLE — include all imports, Config, and Strategy.\n"
            "- Use manual indicators (deque + math) — do NOT import nautilus_trader.indicators.\n"
            "\n"
            "[STRATEGY CHAT CONTEXT]\n"
            f"Strategy ID: {strategy.id}\n"
            f"Title: {strategy.title}\n"
            f"Description:\n{description}\n\n"
            f"Current strategy code:\n{strategy_code}\n"
            "[STRATEGY CHAT RULES]\n"
            "You are collaborating on this specific strategy.\n"
            "For any backtest request in this strategy chat, assume the system should use the currently saved strategy_code for this strategy.\n"
            "Do not claim the strategy requires separate perception/decision/execution/risk dimensions before backtesting.\n"
            "If the user explicitly asks to automatically backtest and keep fixing the code until there is at least one trade, treat success as a completed backtest with total_trades >= 1.\n"
            "That auto-fix mode may only change strategy_code and has a maximum of 3 code-fix rounds.\n"
            "Every code-fix round must include a short summary of what changed and why.\n"
            "If the user asks to directly update the strategy title or description, put the final values at the end of your reply using:\n"
            "<strategy_description_update>\n"
            "<title>Optional updated title</title>\n"
            "<description>Updated strategy description</description>\n"
            "</strategy_description_update>\n"
            "If the user asks to change strategy code, explain the change normally, then put the full proposed code at the end of your reply using:\n"
            "<strategy_code_proposal>\n"
            "<title>Short proposal title</title>\n"
            "<summary>What changed and why</summary>\n"
            "<code>\n"
            "# full strategy code here\n"
            "</code>\n"
            "</strategy_code_proposal>\n"
            "Never claim the strategy code has already been applied unless the user has explicitly confirmed it.\n"
            "\n"
            "=== CHAT-FIRST STRATEGY GENERATION ===\n"
            "If the user asks you to CREATE or GENERATE a new strategy, output the full Python strategy code "
            "directly in a markdown code fence (```python ... ```). The system will automatically extract your "
            "code, save it as the current strategy, and run a backtest.\n"
            "Do NOT call any generate_trading_strategy tool. Just write the code in the chat.\n"
            "Before the code block, briefly explain your design: what indicators, what entry/exit logic, what risk rules.\n"
            "After the code block, the system will show the backtest result. If trades==0 or the backtest fails, "
            "you can fix the code directly in the same conversation.\n"
            "\n"
            "When writing strategy code, ALWAYS follow the NautilusTrader API reference below.\n"
            "[/STRATEGY CHAT RULES]\n"
            "[/STRATEGY CHAT CONTEXT]\n"
            "\n"
            "[NAUTILUS TRADER API REFERENCE]\n"
            f"{api_ref}\n"
        )

    async def apply_strategy_description_update(
        self,
        *,
        chat_session_id: UUID,
        user_id: UUID,
        title: str | None = None,
        description: str | None = None,
    ) -> Strategy | None:
        """Apply a title and/or description update for the bound strategy session."""
        strategy = await self._get_accessible_strategy_for_chat_session(
            chat_session_id,
            user_id,
        )
        if strategy is None:
            return None

        fields: dict[str, str] = {}
        if title and title.strip():
            fields["title"] = title.strip()
        if description and description.strip():
            fields["description"] = description.strip()
        if not fields:
            return None

        strategy_service = _load_strategy_service_class()(db=self._db)
        return await strategy_service.update(strategy.id, **fields)

    async def create_strategy_code_proposal_for_chat(
        self,
        *,
        chat_session_id: UUID,
        user_id: UUID,
        title: str | None,
        summary: str | None,
        proposed_code: str,
    ) -> StrategyCodeProposal | None:
        """Persist a code proposal for whichever strategy owns the bound chat session."""
        strategy = await self._get_accessible_strategy_for_chat_session(
            chat_session_id,
            user_id,
        )
        if strategy is None:
            return None

        return await self.create_strategy_code_proposal(
            strategy_id=strategy.id,
            chat_session_id=chat_session_id,
            user_id=user_id,
            title=title,
            summary=summary,
            proposed_code=proposed_code,
        )

    async def create_strategy_code_proposal(
        self,
        *,
        strategy_id: UUID,
        chat_session_id: UUID,
        user_id: UUID,
        title: str | None,
        summary: str | None,
        proposed_code: str,
    ) -> StrategyCodeProposal | None:
        """Persist a strategy code proposal for the bound strategy chat session."""
        strategy = await self._get_accessible_strategy_for_chat_session(
            chat_session_id,
            user_id,
        )
        if strategy is None or strategy.id != strategy_id:
            return None

        proposal = StrategyCodeProposal(
            strategy_id=strategy_id,
            chat_session_id=chat_session_id,
            title=title.strip() if title else None,
            summary=summary.strip() if summary else None,
            proposed_code=proposed_code,
            status="pending",
        )
        async with self._db.session() as session:
            session.add(proposal)
            await session.flush()
            await session.refresh(proposal)
            return proposal

    async def apply_strategy_code_proposal(
        self,
        *,
        strategy_id: UUID,
        proposal_id: UUID,
        user_id: UUID,
    ) -> StrategyCodeProposalApplyResult | None:
        """Apply a stored proposal to the owning strategy and mark it applied."""
        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            proposal = await session.get(StrategyCodeProposal, proposal_id)
            if (
                strategy is None
                or proposal is None
                or proposal.strategy_id != strategy_id
            ):
                return None

            if proposal.chat_session_id is not None:
                chat_session = await self._chat_service.get_session(
                    proposal.chat_session_id,
                    user_id=user_id,
                )
                if chat_session is None:
                    return None

            from bitget_agent.services.trading.backtest_runner import BacktestRunner

            normalized_code = BacktestRunner.normalize_strategy_code(
                proposal.proposed_code
            )
            strategy.strategy_code = normalized_code
            strategy.user_config_json = _strategy_config_json(normalized_code)
            strategy.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            proposal.status = "applied"
            session.add(strategy)
            session.add(proposal)
            await session.flush()
            await session.refresh(strategy)
            await session.refresh(proposal)
            return StrategyCodeProposalApplyResult(strategy=strategy, proposal=proposal)

    async def _clear_chat_session_binding(
        self,
        strategy_id: UUID,
        chat_session_id: UUID,
    ) -> None:
        """Clear a stale strategy binding if it still points at ``chat_session_id``."""
        async with self._db.session() as session:
            await session.execute(
                update(Strategy)
                .where(
                    Strategy.id == strategy_id,
                    Strategy.chat_session_id == chat_session_id,
                )
                .values(chat_session_id=None)
            )

    async def _cleanup_orphan_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> None:
        """Soft-delete a just-created session that lost the binding race."""
        await self._chat_service.delete_session(session_id, user_id, soft=True)

    async def _add_strategy_chat_greeting(
        self,
        session_id: UUID,
        strategy_title: str,
    ) -> None:
        """Append the initial strategy greeting when supported by the chat service."""
        add_message = getattr(self._chat_service, "add_message", None)
        if add_message is None:
            return
        greeting = f"一起来完善策略 **{strategy_title}**，你想怎么调整？"
        await add_message(
            session_id,
            role="assistant",
            content=greeting,
        )

    async def get_or_create_chat_session(
        self,
        strategy_id: UUID,
        user_id: UUID,
    ) -> StrategyChatSessionBinding | None:
        """Return the existing bound chat session or create one."""
        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            if strategy is None:
                return None
            strategy_title = strategy.title
            existing_session_id = strategy.chat_session_id

        if existing_session_id is not None:
            existing_session = await self._chat_service.get_session(
                existing_session_id,
                user_id=user_id,
            )
            if existing_session is not None:
                # If session was cleared, re-insert greeting
                if existing_session.message_count == 0:
                    await self._add_strategy_chat_greeting(
                        existing_session.id,
                        strategy_title,
                    )
                return StrategyChatSessionBinding(
                    strategy_id=strategy_id,
                    chat_session_id=existing_session.id,
                    created=False,
                )
            await self._clear_chat_session_binding(strategy_id, existing_session_id)

        new_session = await self._chat_service.create_session(
            user_id,
            name=f"Strategy: {strategy_title}",
            metadata={
                "strategy_id": str(strategy_id),
                "strategy_chat": True,
            },
        )

        # Insert initial assistant greeting so the chat opens with context,
        # not a blank "Hi, what can I do for you?" prompt.
        await self._add_strategy_chat_greeting(
            new_session.id,
            strategy_title,
        )

        async with self._db.session() as session:
            result = await session.execute(
                update(Strategy)
                .where(
                    Strategy.id == strategy_id,
                    Strategy.chat_session_id.is_(None),
                )
                .values(chat_session_id=new_session.id)
            )
            if result.rowcount and result.rowcount > 0:
                return StrategyChatSessionBinding(
                    strategy_id=strategy_id,
                    chat_session_id=new_session.id,
                    created=True,
                )

            strategy = await session.get(Strategy, strategy_id)
            winning_session_id = (
                None if strategy is None else strategy.chat_session_id
            )

        await self._cleanup_orphan_session(new_session.id, user_id)

        if winning_session_id is None:
            return None

        winning_session = await self._chat_service.get_session(
            winning_session_id,
            user_id=user_id,
        )
        if winning_session is None:
            await self._clear_chat_session_binding(strategy_id, winning_session_id)
            return None

        return StrategyChatSessionBinding(
            strategy_id=strategy_id,
            chat_session_id=winning_session.id,
            created=False,
        )


def get_strategy_chat_service() -> StrategyChatService:
    """FastAPI dependency for ``StrategyChatService``."""
    return StrategyChatService()
