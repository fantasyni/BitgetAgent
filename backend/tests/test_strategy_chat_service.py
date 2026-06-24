"""Unit tests for dedicated strategy chat session binding."""

from __future__ import annotations

import importlib.util
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

import bitget_agent.services.database.models  # noqa: F401
from bitget_agent.services.database.models.message import ChatSession
from bitget_agent.services.database.models.strategy import Strategy
from bitget_agent.services.database.models.strategy_code_proposal import (
    StrategyCodeProposal,
)


def _load_strategy_chat_service_class():
    module_name = "tests._strategy_chat_service"
    if module_name in sys.modules:
        module = sys.modules[module_name]
    else:
        path = (
            Path(__file__).resolve().parents[1]
            / "bitget_agent"
            / "services"
            / "trading"
            / "strategy_chat_service.py"
        )
        spec = importlib.util.spec_from_file_location(module_name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.StrategyChatService


def _db_shim(factory: sessionmaker):
    class _DbShim:
        def session(self):
            @asynccontextmanager
            async def _session_cm():
                async with factory() as session:
                    try:
                        yield session
                        await session.commit()
                    except Exception:
                        await session.rollback()
                        raise

            return _session_cm()

    return _DbShim()


@pytest.mark.asyncio
async def test_get_or_create_chat_session_reuses_existing_binding() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    existing_session_id = uuid4()

    async with factory() as session:
        session.add(Strategy(id=strategy_id, title="EMA Cross", chat_session_id=existing_session_id))
        await session.commit()

    class _FakeChatService:
        def __init__(self) -> None:
            self.create_calls = 0

        async def get_session(self, session_id: UUID, *, user_id: UUID | None = None) -> ChatSession | None:
            assert session_id == existing_session_id
            assert user_id == existing_user_id
            return ChatSession(id=session_id, user_id=user_id, name="Strategy: EMA Cross")

        async def create_session(self, *args, **kwargs) -> ChatSession:
            self.create_calls += 1
            raise AssertionError("create_session should not be called when binding already exists")

    existing_user_id = user_id
    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    binding = await service.get_or_create_chat_session(strategy_id, user_id)

    assert binding is not None
    assert binding.strategy_id == strategy_id
    assert binding.chat_session_id == existing_session_id
    assert binding.created is False

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_or_create_chat_session_creates_and_persists_binding() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    new_session_id = uuid4()

    async with factory() as session:
        session.add(Strategy(id=strategy_id, title="Breakout Bot"))
        await session.commit()

    class _FakeChatService:
        def __init__(self) -> None:
            self.calls: list[tuple[UUID, dict[str, object]]] = []

        async def get_session(self, session_id: UUID, *, user_id: UUID | None = None) -> ChatSession | None:
            return None

        async def create_session(
            self,
            user_id: UUID,
            *,
            name: str | None = None,
            flow_id=None,
            metadata: dict[str, object] | None = None,
        ) -> ChatSession:
            self.calls.append((user_id, {"name": name, "metadata": metadata}))
            return ChatSession(id=new_session_id, user_id=user_id, name=name)

    fake_chat = _FakeChatService()
    service = StrategyChatService(db=_db_shim(factory), chat_service=fake_chat)

    binding = await service.get_or_create_chat_session(strategy_id, user_id)

    assert binding is not None
    assert binding.strategy_id == strategy_id
    assert binding.chat_session_id == new_session_id
    assert binding.created is True
    assert fake_chat.calls == [
        (
            user_id,
            {
                "name": "Strategy: Breakout Bot",
                "metadata": {
                    "strategy_id": str(strategy_id),
                    "strategy_chat": True,
                },
            },
        )
    ]

    async with factory() as session:
        strategy = await session.get(Strategy, strategy_id)
        assert strategy is not None
        assert strategy.chat_session_id == new_session_id

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_or_create_chat_session_returns_none_for_missing_strategy() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    class _FakeChatService:
        async def get_session(self, session_id: UUID, *, user_id: UUID | None = None) -> ChatSession | None:
            return None

        async def create_session(self, *args, **kwargs) -> ChatSession:
            raise AssertionError("create_session should not be called when strategy is missing")

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    binding = await service.get_or_create_chat_session(uuid4(), uuid4())

    assert binding is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_strategy_code_proposal_persists_core_fields() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    chat_session_id = uuid4()

    async with factory() as session:
        session.add(Strategy(id=strategy_id, title="Proposal Parent"))
        session.add(ChatSession(id=chat_session_id, user_id=uuid4(), name="Strategy: Proposal Parent"))
        await session.commit()

    async with factory() as session:
        proposal = StrategyCodeProposal(
            strategy_id=strategy_id,
            chat_session_id=chat_session_id,
            title="Revision 1",
            summary="Adds stop-loss handling",
            proposed_code="class DemoStrategy: pass",
            status="pending",
        )
        session.add(proposal)
        await session.commit()
        await session.refresh(proposal)
        proposal_id = proposal.id

    async with factory() as session:
        stored = await session.get(StrategyCodeProposal, proposal_id)
        assert stored is not None
        assert stored.strategy_id == strategy_id
        assert stored.chat_session_id == chat_session_id
        assert stored.title == "Revision 1"
        assert stored.summary == "Adds stop-loss handling"
        assert stored.proposed_code == "class DemoStrategy: pass"
        assert stored.status == "pending"

    await engine.dispose()


@pytest.mark.asyncio
async def test_build_strategy_chat_context_returns_bound_strategy_details() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    chat_session_id = uuid4()

    async with factory() as session:
        session.add(
            ChatSession(id=chat_session_id, user_id=user_id, name="Strategy: EMA Context")
        )
        session.add(
            Strategy(
                id=strategy_id,
                title="EMA Context",
                description="Fast EMA crosses above slow EMA on 4h candles.",
                strategy_code="class EmaContextStrategy: pass",
                chat_session_id=chat_session_id,
            )
        )
        await session.commit()

    class _FakeChatService:
        async def get_session(
            self, session_id: UUID, *, user_id: UUID | None = None
        ) -> ChatSession | None:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or stored.user_id != user_id:
                    return None
                return stored

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    context = await service.build_strategy_chat_context(chat_session_id, user_id)

    assert context is not None
    assert "STRATEGY CHAT CONTEXT" in context
    assert str(strategy_id) in context
    assert "EMA Context" in context
    assert "Fast EMA crosses above slow EMA" in context
    assert "class EmaContextStrategy: pass" in context

    await engine.dispose()


@pytest.mark.asyncio
async def test_create_strategy_code_proposal_persists_record() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    chat_session_id = uuid4()

    async with factory() as session:
        session.add(ChatSession(id=chat_session_id, user_id=user_id, name="Strategy: Proposal Parent"))
        session.add(Strategy(id=strategy_id, title="Proposal Parent", chat_session_id=chat_session_id))
        await session.commit()

    class _FakeChatService:
        async def get_session(
            self, session_id: UUID, *, user_id: UUID | None = None
        ) -> ChatSession | None:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or stored.user_id != user_id:
                    return None
                return stored

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    proposal = await service.create_strategy_code_proposal(
        strategy_id=strategy_id,
        chat_session_id=chat_session_id,
        user_id=user_id,
        title="Revision 2",
        summary="Tightens risk management",
        proposed_code="class ManagedRiskStrategy: pass",
    )

    assert proposal.strategy_id == strategy_id
    assert proposal.chat_session_id == chat_session_id
    assert proposal.title == "Revision 2"
    assert proposal.summary == "Tightens risk management"
    assert proposal.proposed_code == "class ManagedRiskStrategy: pass"
    assert proposal.status == "pending"

    async with factory() as session:
        stored = await session.get(StrategyCodeProposal, proposal.id)
        assert stored is not None
        assert stored.proposed_code == "class ManagedRiskStrategy: pass"

    await engine.dispose()


@pytest.mark.asyncio
async def test_apply_strategy_code_proposal_updates_strategy_and_marks_applied() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    chat_session_id = uuid4()

    async with factory() as session:
        session.add(ChatSession(id=chat_session_id, user_id=user_id, name="Strategy: Apply Parent"))
        session.add(
            Strategy(
                id=strategy_id,
                title="Apply Parent",
                strategy_code="class OldStrategy: pass",
                chat_session_id=chat_session_id,
            )
        )
        proposal = StrategyCodeProposal(
            strategy_id=strategy_id,
            chat_session_id=chat_session_id,
            title="Revision 3",
            summary="Adds trailing stop",
            proposed_code="class NewStrategy: pass",
            status="pending",
        )
        session.add(proposal)
        await session.commit()
        await session.refresh(proposal)
        proposal_id = proposal.id

    class _FakeChatService:
        async def get_session(
            self, session_id: UUID, *, user_id: UUID | None = None
        ) -> ChatSession | None:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or stored.user_id != user_id:
                    return None
                return stored

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    result = await service.apply_strategy_code_proposal(
        strategy_id=strategy_id,
        proposal_id=proposal_id,
        user_id=user_id,
    )

    assert result is not None
    assert result.strategy.id == strategy_id
    assert result.strategy.strategy_code == "class NewStrategy: pass"
    assert result.proposal.id == proposal_id
    assert result.proposal.status == "applied"

    async with factory() as session:
        strategy = await session.get(Strategy, strategy_id)
        stored = await session.get(StrategyCodeProposal, proposal_id)
        assert strategy is not None
        assert strategy.strategy_code == "class NewStrategy: pass"
        assert stored is not None
        assert stored.status == "applied"

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_or_create_chat_session_returns_existing_binding_when_race_loses() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    competing_session_id = uuid4()
    orphan_session_id = uuid4()

    async with factory() as session:
        session.add(Strategy(id=strategy_id, title="Race Bot"))
        session.add(ChatSession(id=competing_session_id, user_id=user_id, name="Strategy: Race Bot"))
        await session.commit()

    class _FakeChatService:
        async def get_session(self, session_id: UUID, *, user_id: UUID | None = None) -> ChatSession | None:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or not stored.is_active:
                    return None
                if user_id is not None and stored.user_id != user_id:
                    return None
                return stored

        async def create_session(
            self,
            user_id: UUID,
            *,
            name: str | None = None,
            flow_id=None,
            metadata: dict[str, object] | None = None,
        ) -> ChatSession:
            async with factory() as session:
                orphan = ChatSession(id=orphan_session_id, user_id=user_id, name=name)
                session.add(orphan)
                await session.execute(
                    update(Strategy)
                    .where(Strategy.id == strategy_id)
                    .values(chat_session_id=competing_session_id)
                )
                await session.commit()
            async with factory() as session:
                stored = await session.get(ChatSession, orphan_session_id)
                assert stored is not None
                return stored

        async def delete_session(
            self,
            session_id: UUID,
            user_id: UUID,
            *,
            soft: bool = True,
        ) -> bool:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or stored.user_id != user_id:
                    return False
                if soft:
                    stored.is_active = False
                    session.add(stored)
                else:
                    await session.delete(stored)
                await session.commit()
                return True

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    binding = await service.get_or_create_chat_session(strategy_id, user_id)

    assert binding is not None
    assert binding.strategy_id == strategy_id
    assert binding.chat_session_id == competing_session_id
    assert binding.created is False

    async with factory() as session:
        strategy = await session.get(Strategy, strategy_id)
        orphan = await session.get(ChatSession, orphan_session_id)
        assert strategy is not None
        assert strategy.chat_session_id == competing_session_id
        assert orphan is not None
        assert orphan.is_active is False

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_or_create_chat_session_returns_none_when_race_winner_is_inaccessible() -> None:
    StrategyChatService = _load_strategy_chat_service_class()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    strategy_id = uuid4()
    user_id = uuid4()
    inaccessible_session_id = uuid4()
    orphan_session_id = uuid4()

    async with factory() as session:
        session.add(Strategy(id=strategy_id, title="Race Bot"))
        await session.commit()

    class _FakeChatService:
        async def get_session(self, session_id: UUID, *, user_id: UUID | None = None) -> ChatSession | None:
            return None

        async def create_session(
            self,
            user_id: UUID,
            *,
            name: str | None = None,
            flow_id=None,
            metadata: dict[str, object] | None = None,
        ) -> ChatSession:
            async with factory() as session:
                session.add(ChatSession(id=orphan_session_id, user_id=user_id, name=name))
                await session.execute(
                    update(Strategy)
                    .where(Strategy.id == strategy_id)
                    .values(chat_session_id=inaccessible_session_id)
                )
                await session.commit()
            async with factory() as session:
                stored = await session.get(ChatSession, orphan_session_id)
                assert stored is not None
                return stored

        async def delete_session(
            self,
            session_id: UUID,
            user_id: UUID,
            *,
            soft: bool = True,
        ) -> bool:
            async with factory() as session:
                stored = await session.get(ChatSession, session_id)
                if stored is None or stored.user_id != user_id:
                    return False
                stored.is_active = False
                session.add(stored)
                await session.commit()
                return True

    service = StrategyChatService(db=_db_shim(factory), chat_service=_FakeChatService())

    binding = await service.get_or_create_chat_session(strategy_id, user_id)

    assert binding is None

    async with factory() as session:
        strategy = await session.get(Strategy, strategy_id)
        orphan = await session.get(ChatSession, orphan_session_id)
        assert strategy is not None
        assert strategy.chat_session_id is None
        assert orphan is not None
        assert orphan.is_active is False

    await engine.dispose()
