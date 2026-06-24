"""SQLite-only parity: empty DB can run the full Alembic migration chain."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_alembic_upgrade_head_on_empty_sqlite() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        dbpath = tf.name
    try:
        env = os.environ.copy()
        env["DB_DRIVER"] = "sqlite+aiosqlite"
        env["DB_SQLITE_PATH"] = dbpath
        cp = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert cp.returncode == 0, f"{cp.stdout}\n{cp.stderr}"
    finally:
        Path(dbpath).unlink(missing_ok=True)


def test_alembic_upgrade_head_on_partial_sqlite_adds_strategy_chat_column() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        dbpath = tf.name
    try:
        conn = sqlite3.connect(dbpath)
        conn.execute(
            """
            CREATE TABLE strategies (
                id CHAR(32) PRIMARY KEY,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                title VARCHAR(200) NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()

        env = os.environ.copy()
        env["DB_DRIVER"] = "sqlite+aiosqlite"
        env["DB_SQLITE_PATH"] = dbpath
        cp = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert cp.returncode == 0, f"{cp.stdout}\n{cp.stderr}"

        conn = sqlite3.connect(dbpath)
        strategy_columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(strategies)").fetchall()
        }
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        conn.close()

        assert "chat_session_id" in strategy_columns
        assert "chat_sessions" in tables
        assert "strategy_code_proposals" in tables
    finally:
        Path(dbpath).unlink(missing_ok=True)


def test_alembic_upgrade_head_on_partial_sqlite_with_strategy_defaults() -> None:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        dbpath = tf.name
    try:
        conn = sqlite3.connect(dbpath)
        conn.execute(
            """
            CREATE TABLE chat_sessions (
                id CHAR(32) PRIMARY KEY,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                name VARCHAR(255) NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE strategies (
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                id CHAR(32) PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                description TEXT,
                backtest_return_pct FLOAT,
                live_return_pct FLOAT,
                backtest_max_drawdown_pct FLOAT,
                live_max_drawdown_pct FLOAT,
                total_trades INTEGER NOT NULL DEFAULT 0,
                strategy_code TEXT,
                market_type VARCHAR(20) NOT NULL DEFAULT 'contract',
                execution_mode VARCHAR(20) NOT NULL DEFAULT 'signal_only',
                user_config_json TEXT
            )
            """
        )
        conn.commit()
        conn.close()

        env = os.environ.copy()
        env["DB_DRIVER"] = "sqlite+aiosqlite"
        env["DB_SQLITE_PATH"] = dbpath
        cp = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert cp.returncode == 0, f"{cp.stdout}\n{cp.stderr}"

        conn = sqlite3.connect(dbpath)
        defaults = {
            row[1]: row[4]
            for row in conn.execute("PRAGMA table_info(strategies)").fetchall()
        }
        conn.close()

        assert defaults["market_type"] == "'contract'"
        assert defaults["execution_mode"] == "'signal_only'"
    finally:
        Path(dbpath).unlink(missing_ok=True)
