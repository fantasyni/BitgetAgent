"""Strategy backtest record model for historical backtest records."""

from typing import Optional
from uuid import UUID

from sqlmodel import Column, Field, SQLModel, Text

from bitget_agent.services.database.models.base import BaseModel


class StrategyBacktestRecord(BaseModel, table=True):
    """Backtest execution record for a trading strategy."""

    __tablename__ = "strategy_backtest_records"

    # ── 关联策略 ──
    strategy_id: UUID = Field(
        foreign_key="strategies.id",
        description="关联策略 ID",
    )

    # ── 回测配置 JSON ──
    config_json: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="回测配置 JSON（symbol, timeframe, start_date, end_date, initial_capital, position_pct, stop_loss_pct, take_profit_pct 等）",
    )

    # ── 回测结果 JSON ──
    result_json: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="回测结果 JSON（final_equity, return_pct, max_drawdown_pct, sharpe_ratio, win_rate_pct, profit_factor, total_trades, winning_trades, losing_trades, equity_curve 等）",
    )

    # ── 状态 ──
    error_message: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="错误信息（失败时）",
    )
    status: str = Field(
        default="running",
        max_length=20,
        description="running / completed / failed",
    )
