"""Add strategy chat-session support."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260610_strategy_chat_support"
down_revision = None
branch_labels = None
depends_on = None


def _table_names() -> set[str]:
    bind = op.get_bind()
    return set(sa.inspect(bind).get_table_names())


def _column_names(table_name: str) -> set[str]:
    bind = op.get_bind()
    return {
        column["name"]
        for column in sa.inspect(bind).get_columns(table_name)
    }


def _index_names(table_name: str) -> set[str]:
    bind = op.get_bind()
    return {
        index["name"]
        for index in sa.inspect(bind).get_indexes(table_name)
    }


def upgrade() -> None:
    tables = _table_names()

    # This repo currently has no earlier Alembic revisions. On an empty SQLite
    # database, create the full modeled schema first so this head revision stays
    # runnable while still serving as the compatibility point for existing DBs.
    # Do not return early: partially initialized DBs may still need the explicit
    # ``strategies.chat_session_id`` patch below because ``create_all()`` does
    # not alter tables that already exist.
    if "strategies" not in tables or "chat_sessions" not in tables:
        from sqlmodel import SQLModel
        import bitget_agent.services.database.models  # noqa: F401

        bind = op.get_bind()
        SQLModel.metadata.create_all(bind=bind)
        tables = _table_names()

    if "chat_session_id" not in _column_names("strategies"):
        bind = op.get_bind()
        if bind.dialect.name == "sqlite":
            # SQLite can add a nullable FK-like column directly, but table
            # recreation may re-emit legacy defaults such as DEFAULT ("contract"),
            # which newer SQLite rejects as non-constant. Avoid full table copy.
            op.add_column(
                "strategies",
                sa.Column("chat_session_id", sa.Uuid(), nullable=True),
            )
        else:
            with op.batch_alter_table("strategies", recreate="always") as batch_op:
                batch_op.add_column(
                    sa.Column("chat_session_id", sa.Uuid(), nullable=True),
                )
                batch_op.create_foreign_key(
                    "fk_strategies_chat_session_id_chat_sessions",
                    "chat_sessions",
                    ["chat_session_id"],
                    ["id"],
                )

    if "ix_strategies_chat_session_id" not in _index_names("strategies"):
        op.create_index(
            "ix_strategies_chat_session_id",
            "strategies",
            ["chat_session_id"],
            unique=False,
        )

    if "strategy_code_proposals" not in tables:
        op.create_table(
            "strategy_code_proposals",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("strategy_id", sa.Uuid(), nullable=False),
            sa.Column("chat_session_id", sa.Uuid(), nullable=True),
            sa.Column("title", sa.String(length=200), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("proposed_code", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.ForeignKeyConstraint(["chat_session_id"], ["chat_sessions.id"]),
            sa.ForeignKeyConstraint(["strategy_id"], ["strategies.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_strategy_code_proposals_strategy_id",
            "strategy_code_proposals",
            ["strategy_id"],
            unique=False,
        )
        op.create_index(
            "ix_strategy_code_proposals_chat_session_id",
            "strategy_code_proposals",
            ["chat_session_id"],
            unique=False,
        )


def downgrade() -> None:
    tables = _table_names()

    if "strategy_code_proposals" in tables:
        op.drop_index(
            "ix_strategy_code_proposals_chat_session_id",
            table_name="strategy_code_proposals",
        )
        op.drop_index(
            "ix_strategy_code_proposals_strategy_id",
            table_name="strategy_code_proposals",
        )
        op.drop_table("strategy_code_proposals")

    if "strategies" in tables and "chat_session_id" in _column_names("strategies"):
        index_names = _index_names("strategies")
        if "ix_strategies_chat_session_id" in index_names:
            op.drop_index("ix_strategies_chat_session_id", table_name="strategies")
        with op.batch_alter_table("strategies", recreate="always") as batch_op:
            batch_op.drop_column("chat_session_id")
