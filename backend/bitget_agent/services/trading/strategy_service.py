"""Strategy CRUD service for persistence and code generation."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from bitget_agent.config.settings import get_settings
from bitget_agent.services.database.models.strategy import Strategy
from bitget_agent.services.database.service import DatabaseService

logger = structlog.get_logger(__name__)


def _load_strategy_generator_class() -> type[Any]:
    """Load ``StrategyGenerator`` without importing the trading package init."""
    module_name = "bitget_agent._strategy_generator_direct"
    module = sys.modules.get(module_name)
    if module is None:
        path = Path(__file__).with_name("strategy_generator.py")
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Failed to load strategy_generator.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.StrategyGenerator


def _strategy_config_json(strategy_code: str | None) -> str | None:
    if not strategy_code:
        return None
    from bitget_agent.services.trading.backtest_runner import BacktestRunner

    normalized_code = BacktestRunner.normalize_strategy_code(strategy_code)
    schema = BacktestRunner.extract_strategy_config_schema(normalized_code)
    if not schema.get("strategy_config") and not schema.get("user_config_schema"):
        return None
    return json.dumps(schema, default=str)


class StrategyService:
    """CRUD operations for trading strategies."""

    def __init__(self, db: DatabaseService | None = None) -> None:
        self._db = db or DatabaseService(get_settings())
        self._generator = None

    def _get_generator(self) -> Any:
        if self._generator is None:
            generator_cls = _load_strategy_generator_class()
            self._generator = generator_cls()
        return self._generator

    async def _create_persisted_strategy(
        self,
        *,
        title: str,
        description: str,
        strategy_code: str | None,
    ) -> Strategy:
        from bitget_agent.services.trading.backtest_runner import BacktestRunner

        normalized_code = BacktestRunner.normalize_strategy_code(strategy_code)

        async with self._db.session() as session:
            strategy = Strategy(
                title=title,
                description=description,
                strategy_code=normalized_code if normalized_code else None,
                user_config_json=_strategy_config_json(normalized_code),
                total_trades=0,
            )
            session.add(strategy)
            await session.commit()
            await session.refresh(strategy)

            logger.info(
                "Strategy created",
                id=str(strategy.id),
                title=title,
                code_len=len(normalized_code) if normalized_code else 0,
            )
            return strategy

    async def create(self, description: str) -> Strategy:
        """Create a strategy from a natural-language description."""
        title = self._extract_title(description)
        clean_desc = self._clean_description(description)
        spec = await self._get_generator().generate_llm(description)
        return await self.create_from_spec(
            description=description,
            spec=spec,
        )

    async def create_from_spec(
        self,
        *,
        description: str,
        spec: Any,
    ) -> Strategy:
        """Persist a strategy from an already-generated spec without regenerating it."""
        title = self._extract_title(description)
        clean_desc = self._clean_description(description)
        return await self._create_persisted_strategy(
            title=title,
            description=clean_desc,
            strategy_code=getattr(spec, "strategy_code", None),
        )

    async def get(self, strategy_id: UUID) -> Strategy | None:
        """Get a single strategy by ID."""
        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            if strategy is None:
                return None
            await self._normalize_strategy_code_field(session, strategy)
            await self._hydrate_user_config_json(session, strategy)
            return strategy

    async def list(self, page: int = 1, size: int = 20) -> tuple[list[Strategy], int]:
        """List strategies with pagination."""
        async with self._db.session() as session:
            total_result = await session.execute(
                select(func.count()).select_from(Strategy)
            )
            total = total_result.scalar() or 0
            result = await session.execute(
                select(Strategy)
                .order_by(Strategy.created_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
            items = list(result.scalars().all())
            for strategy in items:
                await self._normalize_strategy_code_field(session, strategy)
                await self._hydrate_user_config_json(session, strategy)
            return items, total

    async def update(self, strategy_id: UUID, **fields: Any) -> Strategy | None:
        """Update strategy fields."""
        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            if strategy is None:
                return None

            allowed = {
                "title",
                "description",
                "strategy_code",
                "chat_session_id",
                "backtest_return_pct",
                "live_return_pct",
                "backtest_max_drawdown_pct",
                "live_max_drawdown_pct",
                "total_trades",
                "market_type",
                "execution_mode",
                "user_config_json",
            }
            for key, value in fields.items():
                if key in allowed and value is not None:
                    setattr(strategy, key, value)
            if "strategy_code" in fields and fields.get("strategy_code"):
                from bitget_agent.services.trading.backtest_runner import BacktestRunner

                normalized_code = BacktestRunner.normalize_strategy_code(fields["strategy_code"])
                strategy.strategy_code = normalized_code
                strategy.user_config_json = _strategy_config_json(normalized_code)

            strategy.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            session.add(strategy)
            await session.commit()
            await session.refresh(strategy)
            logger.info("Strategy updated", id=str(strategy_id))
            return strategy

    async def bind_chat_session(
        self,
        strategy_id: UUID,
        chat_session_id: UUID,
    ) -> Strategy | None:
        """Attach a dedicated chat session to a strategy."""
        return await self.update(strategy_id, chat_session_id=chat_session_id)

    async def delete(self, strategy_id: UUID) -> bool:
        """Delete a strategy and its related records."""
        from sqlalchemy import delete as sa_delete
        from bitget_agent.services.database.models.strategy_backtest_record import StrategyBacktestRecord
        from bitget_agent.services.database.models.strategy_code_proposal import StrategyCodeProposal

        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            if strategy is None:
                return False
            # Cascade-delete related records first
            await session.execute(
                sa_delete(StrategyBacktestRecord).where(StrategyBacktestRecord.strategy_id == strategy_id)
            )
            await session.execute(
                sa_delete(StrategyCodeProposal).where(StrategyCodeProposal.strategy_id == strategy_id)
            )
            await session.delete(strategy)
            await session.commit()
            logger.info("Strategy deleted", id=str(strategy_id))
            return True

    async def generate_code(self, strategy_id: UUID) -> Strategy | None:
        """Re-generate strategy code from the stored description."""
        async with self._db.session() as session:
            strategy = await session.get(Strategy, strategy_id)
            if strategy is None or not strategy.description:
                return None

            spec = await self._get_generator().generate_llm(strategy.description)
            from bitget_agent.services.trading.backtest_runner import BacktestRunner

            normalized_code = BacktestRunner.normalize_strategy_code(spec.strategy_code)
            strategy.strategy_code = normalized_code if normalized_code else None
            strategy.user_config_json = _strategy_config_json(normalized_code)
            strategy.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            session.add(strategy)
            await session.commit()
            await session.refresh(strategy)
            logger.info("Strategy code regenerated", id=str(strategy_id))
            return strategy

    async def _hydrate_user_config_json(
        self,
        session: AsyncSession,
        strategy: Strategy,
    ) -> None:
        """Backfill editable config for old strategies on first read."""
        if strategy.user_config_json or not strategy.strategy_code:
            return
        hydrated = _strategy_config_json(strategy.strategy_code)
        if not hydrated:
            return
        strategy.user_config_json = hydrated
        strategy.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.add(strategy)
        await session.flush()

    async def _normalize_strategy_code_field(
        self,
        session: AsyncSession,
        strategy: Strategy,
    ) -> None:
        """Repair legacy strategy_code values that accidentally store payload JSON."""
        if not strategy.strategy_code:
            return
        from bitget_agent.services.trading.backtest_runner import BacktestRunner

        normalized = BacktestRunner.normalize_strategy_code(strategy.strategy_code)
        if not normalized or normalized == strategy.strategy_code:
            return
        strategy.strategy_code = normalized
        strategy.user_config_json = _strategy_config_json(normalized)
        strategy.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.add(strategy)
        await session.flush()

    @staticmethod
    def _clean_description(text: str) -> str:
        """Extract key strategy content, stripping markdown and boilerplate labels."""
        text = re.sub(r"#{2,}\s*", "", text)
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"\*(.+?)\*", r"\1", text)
        text = re.sub(r"`(.+?)`", r"\1", text)
        text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*\d+[.\u3001]\s*", "", text, flags=re.MULTILINE)

        labels = [
            r"策略名称[：:]\s*\S*",
            r"策略标题[：:]",
            r"交易市场[：:]",
            r"时间框架[：:]",
            r"核心理念[：:]?",
            r"入场逻辑[：:]?",
            r"做多条件[（(].*?[)）][：:]?",
            r"做空条件[（(].*?[)）][：:]?",
            r"风控与出场[：:]?",
            r"过滤器[：:]?",
            r"策略参数[（(].*?[)）][：:]?",
            r"出场条件[：:]?",
            r"仓位管理[：:]?",
            r"ATR止损[：:]?",
            r"吊灯止损[（(].*?[)）][：:]?",
            r"可调参数[：:]?",
        ]
        for pattern in labels:
            text = re.sub(pattern, "", text)

        text = re.sub(r"\n{3,}", "\n\n", text)
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        clean = "\n".join(lines)
        return clean[:800] if len(clean) > 800 else clean

    @staticmethod
    def _extract_title(description: str) -> str:
        """Extract a clean strategy title from a natural-language description."""
        text = description.strip()
        first_part = re.split(r"[，。\n]", text)[0].strip()
        first_part = re.sub(
            r"^(策略名称|策略标题|策略名字|标题)[：:]\s*",
            "",
            first_part,
        )
        first_part = re.sub(
            r"(交易品种|交易周期|建议|K线周期|回测区间|初始资金|手续费)[：:].*$",
            "",
            first_part,
        ).strip()
        if len(first_part) > 1:
            return first_part[:50]
        clean = re.sub(
            r"(策略名称|策略标题|交易品种|交易周期|建议)[：:]\s*\S*",
            "",
            description[:100],
        ).strip()
        return clean[:50] if clean else description[:50]
