from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from bitget_agent.services.database.models.strategy import Strategy
from bitget_agent.services.trading.strategy_service import StrategyService


class _TestDB:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise


@pytest.mark.asyncio
async def test_get_backfills_missing_user_config_json_from_strategy_code(tmp_path: Path) -> None:
    db_path = tmp_path / "strategy-service.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    db = _TestDB(session_factory)

    strategy = Strategy(
        id=uuid4(),
        title="Backfill Demo",
        strategy_code="""
from nautilus_trader.config import StrategyConfig

class DemoConfig(StrategyConfig):
    fast_period: int = 12
    slow_period: int = 26
""".strip(),
        user_config_json=None,
    )

    async with db.session() as session:
        session.add(strategy)

    service = StrategyService(db=db)  # type: ignore[arg-type]
    loaded = await service.get(strategy.id)

    assert loaded is not None
    assert loaded.user_config_json is not None
    assert "fast_period" in loaded.user_config_json

    async with db.session() as session:
        persisted = await session.get(Strategy, strategy.id)
        assert persisted is not None
        assert persisted.user_config_json is not None

    await engine.dispose()


@pytest.mark.asyncio
async def test_list_backfills_missing_user_config_json_from_strategy_code(tmp_path: Path) -> None:
    db_path = tmp_path / "strategy-service-list.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    db = _TestDB(session_factory)

    strategy = Strategy(
        id=uuid4(),
        title="List Backfill Demo",
        strategy_code="""
from nautilus_trader.config import StrategyConfig

class DemoConfig(StrategyConfig):
    threshold: float = 1.5
""".strip(),
        user_config_json=None,
    )

    async with db.session() as session:
        session.add(strategy)

    service = StrategyService(db=db)  # type: ignore[arg-type]
    items, total = await service.list(page=1, size=20)

    assert total == 1
    assert len(items) == 1
    assert items[0].user_config_json is not None
    assert "threshold" in items[0].user_config_json

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_normalizes_legacy_payload_stored_in_strategy_code(tmp_path: Path) -> None:
    db_path = tmp_path / "strategy-service-normalize.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    db = _TestDB(session_factory)

    raw_payload = """
"perception": {
  "donchian_period": 20
},
"strategy_code": "from nautilus_trader.config import StrategyConfig\\n\\nclass DemoConfig(StrategyConfig):\\n    fast_period: int = 12\\n"
""".strip()
    strategy = Strategy(
        id=uuid4(),
        title="Legacy Payload Demo",
        strategy_code=raw_payload,
        user_config_json=None,
    )

    async with db.session() as session:
        session.add(strategy)

    service = StrategyService(db=db)  # type: ignore[arg-type]
    loaded = await service.get(strategy.id)

    assert loaded is not None
    assert loaded.strategy_code is not None
    assert loaded.strategy_code.startswith("from nautilus_trader.config import StrategyConfig")
    assert loaded.user_config_json is not None
    assert "fast_period" in loaded.user_config_json

    async with db.session() as session:
        persisted = await session.get(Strategy, strategy.id)
        assert persisted is not None
        assert persisted.strategy_code is not None
        assert persisted.strategy_code.startswith("from nautilus_trader.config import StrategyConfig")

    await engine.dispose()


@pytest.mark.asyncio
async def test_create_from_spec_persists_exact_generated_code_without_regenerating(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "strategy-service-create-from-spec.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    db = _TestDB(session_factory)

    service = StrategyService(db=db)  # type: ignore[arg-type]

    async def _should_not_run(*_args, **_kwargs):
        raise AssertionError("LLM generator should not be called when spec is already provided")

    service._get_generator = lambda: SimpleNamespace(generate_llm=_should_not_run)  # type: ignore[method-assign]

    spec = SimpleNamespace(
        strategy_code="class ExactGeneratedStrategy: pass",
    )
    created = await service.create_from_spec(
        description="Exact generated strategy",
        spec=spec,
    )

    assert created.strategy_code == "class ExactGeneratedStrategy: pass"
    assert created.title == "Exact generated strategy"

    await engine.dispose()
