"""Risk management — pre-trade and post-trade checks.

Responsibilities:
- Position sizing (fixed fraction, Kelly criterion)
- Stop-loss / Take-profit validation
- Max exposure (single position + total)
- Max drawdown circuit breaker
- Daily loss limit
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class RiskDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    REDUCE_SIZE = "reduce_size"


@dataclass
class RiskCheckResult:
    """Result of a risk check."""

    decision: RiskDecision
    reason: str = ""
    suggested_size: Decimal | None = None
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class RiskConfig:
    """Risk management configuration."""

    max_position_pct: Decimal = Decimal("0.10")
    max_drawdown_pct: Decimal = Decimal("0.20")
    default_stop_loss_pct: Decimal = Decimal("0.05")
    default_take_profit_pct: Decimal = Decimal("0.15")
    max_exposure_pct: Decimal = Decimal("1.0")
    daily_loss_limit_pct: Decimal = Decimal("0.05")
    min_risk_reward_ratio: Decimal = Decimal("1.5")
    max_correlation_exposure: int = 3  # max correlated positions


class RiskManager:
    """Pre-trade and post-trade risk management engine.

    Usage:
        rm = RiskManager(RiskConfig(max_position_pct=Decimal("0.1")))
        result = rm.check_entry(
            account_equity=Decimal("10000"),
            entry_price=Decimal("50000"),
            stop_loss=Decimal("48000"),
            position_size=Decimal("0.02"),
        )
        if result.decision == RiskDecision.ALLOW:
            ...  # proceed with order
    """

    def __init__(self, config: RiskConfig | None = None) -> None:
        self.config = config or RiskConfig()
        self._peak_equity: Decimal | None = None
        self._daily_pnl: Decimal = Decimal("0")
        self._daily_loss_limit_hit = False

    # ── Pre-trade checks ─────────────────────────────────────────────────────

    def check_entry(
        self,
        account_equity: Decimal,
        entry_price: Decimal,
        stop_loss: Decimal,
        take_profit: Decimal | None = None,
        position_size: Decimal | None = None,
        current_exposure_pct: Decimal = Decimal("0"),
    ) -> RiskCheckResult:
        """Run all pre-trade risk checks.

        Args:
            account_equity: Current account equity in quote currency.
            entry_price: Planned entry price.
            stop_loss: Stop-loss price.
            take_profit: Take-profit price (optional).
            position_size: Requested position size as fraction of equity.
            current_exposure_pct: Current total exposure as fraction.

        Returns:
            RiskCheckResult with decision and reason.
        """
        # 1. Drawdown check
        result = self._check_drawdown(account_equity)
        if result.decision != RiskDecision.ALLOW:
            return result

        # 2. Daily loss limit
        result = self._check_daily_loss_limit()
        if result.decision != RiskDecision.ALLOW:
            return result

        # 3. Position size check
        if position_size is not None:
            result = self._check_position_size(position_size, current_exposure_pct)
            if result.decision == RiskDecision.DENY:
                return result
            if result.decision == RiskDecision.REDUCE_SIZE:
                position_size = result.suggested_size

        # 4. Exposure check
        if position_size is not None:
            new_exposure = current_exposure_pct + position_size
            if new_exposure > self.config.max_exposure_pct:
                return RiskCheckResult(
                    decision=RiskDecision.REDUCE_SIZE,
                    reason=f"Total exposure {new_exposure:.2%} exceeds max {self.config.max_exposure_pct:.2%}",
                    suggested_size=self.config.max_exposure_pct - current_exposure_pct,
                )

        # 5. Risk-reward ratio check
        if take_profit is not None:
            result = self._check_risk_reward(entry_price, stop_loss, take_profit)
            if result.decision != RiskDecision.ALLOW:
                return result

        # 6. Stop-loss distance check
        result = self._check_stop_distance(entry_price, stop_loss)
        if result.decision != RiskDecision.ALLOW:
            return result

        return RiskCheckResult(
            decision=RiskDecision.ALLOW,
            reason="All risk checks passed",
            suggested_size=position_size,
            metrics={
                "max_position_pct": float(self.config.max_position_pct),
                "max_drawdown_pct": float(self.config.max_drawdown_pct),
                "stop_loss_pct": float(abs(entry_price - stop_loss) / entry_price),
            },
        )

    # ── Individual checks ────────────────────────────────────────────────────

    def _check_drawdown(self, equity: Decimal) -> RiskCheckResult:
        if self._peak_equity is None:
            self._peak_equity = equity

        if equity > self._peak_equity:
            self._peak_equity = equity

        if self._peak_equity <= 0:
            return RiskCheckResult(decision=RiskDecision.ALLOW)

        drawdown = (self._peak_equity - equity) / self._peak_equity
        if drawdown > self.config.max_drawdown_pct:
            return RiskCheckResult(
                decision=RiskDecision.DENY,
                reason=f"Drawdown {drawdown:.2%} exceeds max {self.config.max_drawdown_pct:.2%}",
                metrics={"drawdown": float(drawdown)},
            )
        return RiskCheckResult(decision=RiskDecision.ALLOW)

    def _check_daily_loss_limit(self) -> RiskCheckResult:
        if self._daily_loss_limit_hit:
            return RiskCheckResult(
                decision=RiskDecision.DENY,
                reason="Daily loss limit reached — trading halted",
            )
        return RiskCheckResult(decision=RiskDecision.ALLOW)

    def _check_position_size(
        self, position_size: Decimal, current_exposure: Decimal
    ) -> RiskCheckResult:
        if position_size > self.config.max_position_pct:
            return RiskCheckResult(
                decision=RiskDecision.REDUCE_SIZE,
                reason=f"Position size {position_size:.2%} exceeds max {self.config.max_position_pct:.2%}",
                suggested_size=self.config.max_position_pct,
            )
        return RiskCheckResult(decision=RiskDecision.ALLOW)

    def _check_risk_reward(
        self, entry: Decimal, stop: Decimal, target: Decimal
    ) -> RiskCheckResult:
        if entry <= 0 or stop <= 0 or target <= 0:
            return RiskCheckResult(decision=RiskDecision.ALLOW)

        risk = abs(entry - stop)
        reward = abs(target - entry)
        if risk == 0:
            return RiskCheckResult(decision=RiskDecision.ALLOW)

        rr_ratio = reward / risk
        if rr_ratio < self.config.min_risk_reward_ratio:
            return RiskCheckResult(
                decision=RiskDecision.DENY,
                reason=f"Risk-reward ratio {float(rr_ratio):.2f} below minimum {float(self.config.min_risk_reward_ratio):.2f}",
                metrics={"risk_reward_ratio": float(rr_ratio)},
            )
        return RiskCheckResult(decision=RiskDecision.ALLOW)

    def _check_stop_distance(
        self, entry: Decimal, stop: Decimal
    ) -> RiskCheckResult:
        if entry <= 0:
            return RiskCheckResult(decision=RiskDecision.ALLOW)

        stop_distance_pct = abs(entry - stop) / entry
        if stop_distance_pct > Decimal("0.50"):
            return RiskCheckResult(
                decision=RiskDecision.DENY,
                reason=f"Stop-loss distance {float(stop_distance_pct):.2%} too wide (>50%)",
            )
        return RiskCheckResult(decision=RiskDecision.ALLOW)

    # ── Post-trade / monitoring ──────────────────────────────────────────────

    def update_equity(self, equity: Decimal) -> None:
        """Update peak equity tracking after a trade."""
        if self._peak_equity is None or equity > self._peak_equity:
            self._peak_equity = equity

    def update_daily_pnl(self, pnl: Decimal) -> None:
        """Track daily PnL for loss limit enforcement."""
        self._daily_pnl += pnl
        if self._peak_equity and self._peak_equity > 0:
            daily_loss_pct = -self._daily_pnl / self._peak_equity
            if daily_loss_pct > self.config.daily_loss_limit_pct:
                self._daily_loss_limit_hit = True
                logger.warning(
                    "Daily loss limit hit",
                    daily_pnl=float(self._daily_pnl),
                    daily_loss_pct=float(daily_loss_pct),
                )

    def reset_daily(self) -> None:
        """Reset daily tracking (call at start of trading day)."""
        self._daily_pnl = Decimal("0")
        self._daily_loss_limit_hit = False

    # ── Position sizing methods ──────────────────────────────────────────────

    @staticmethod
    def kelly_criterion(
        win_rate: Decimal,
        avg_win: Decimal,
        avg_loss: Decimal,
    ) -> Decimal:
        """Calculate Kelly criterion position size.

        f* = (p * W - (1-p) * L) / (W * L)
        where p = win rate, W = avg win, L = avg loss
        """
        if avg_win <= 0 or avg_loss <= 0:
            return Decimal("0")
        p = win_rate
        w = avg_win
        l = avg_loss
        kelly = (p * w - (Decimal("1") - p) * l) / (w * l)
        # Use half-Kelly for conservatism
        return max(Decimal("0"), min(kelly / Decimal("2"), Decimal("0.25")))

    @staticmethod
    def fixed_fraction(
        equity: Decimal,
        risk_pct: Decimal,
        entry_price: Decimal,
        stop_price: Decimal,
    ) -> Decimal:
        """Calculate position size using fixed-fraction risk.

        Position size = (equity * risk_pct) / |entry - stop|
        """
        risk_per_unit = abs(entry_price - stop_price)
        if risk_per_unit <= 0:
            return Decimal("0")
        risk_amount = equity * risk_pct
        return risk_amount / risk_per_unit
