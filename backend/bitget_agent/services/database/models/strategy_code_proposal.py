"""Persistence model for strategy code proposals generated during chat."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlmodel import Column, Field, Text

from bitget_agent.services.database.models.base import BaseModel


class StrategyCodeProposal(BaseModel, table=True):
    """A candidate strategy code revision associated with a strategy chat."""

    __tablename__ = "strategy_code_proposals"

    strategy_id: UUID = Field(foreign_key="strategies.id", index=True)
    chat_session_id: Optional[UUID] = Field(
        default=None,
        foreign_key="chat_sessions.id",
        index=True,
    )
    title: Optional[str] = Field(default=None, max_length=200)
    summary: Optional[str] = Field(default=None, sa_column=Column(Text))
    proposed_code: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(default="pending", max_length=32)
