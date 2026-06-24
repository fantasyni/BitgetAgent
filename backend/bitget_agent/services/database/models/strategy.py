"""Strategy model for trading strategy management."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import Column as SaColumn, String, text
from sqlmodel import Column, Field, Text

from bitget_agent.services.database.models.base import BaseModel


class Strategy(BaseModel, table=True):
    """Trading strategy definition and performance tracking."""

    __tablename__ = "strategies"

    title: str = Field(max_length=200, description="Strategy title")
    description: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="Natural-language strategy description",
    )

    backtest_return_pct: Optional[float] = Field(
        default=None,
        description="Backtest return percentage",
    )
    live_return_pct: Optional[float] = Field(
        default=None,
        description="Live return percentage",
    )
    backtest_max_drawdown_pct: Optional[float] = Field(
        default=None,
        description="Backtest max drawdown percentage",
    )
    live_max_drawdown_pct: Optional[float] = Field(
        default=None,
        description="Live max drawdown percentage",
    )

    total_trades: int = Field(default=0, description="Total number of trades")

    strategy_code: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="Generated NautilusTrader strategy source",
    )
    chat_session_id: Optional[UUID] = Field(
        default=None,
        foreign_key="chat_sessions.id",
        index=True,
        description="Dedicated chat session bound to this strategy",
    )

    market_type: str = Field(
        default="contract",
        max_length=20,
        description="spot or contract",
        sa_column=SaColumn(String(20), server_default=text("'contract'")),
    )
    execution_mode: str = Field(
        default="signal_only",
        max_length=20,
        description="signal_only or follow_trade",
        sa_column=SaColumn(String(20), server_default=text("'signal_only'")),
    )
    user_config_json: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="User-editable strategy config schema JSON",
    )
