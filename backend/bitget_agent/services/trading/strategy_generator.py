"""LLM-powered strategy generator — Natural Language → NautilusTrader code.

Uses the project's LLMService to translate user descriptions into complete
NautilusTrader Strategy + Config classes. Falls back to simple templates if
LLM is unavailable.
"""

from __future__ import annotations

import json
import re
from typing import Any

import structlog

from bitget_agent.services.trading.types import (
    DimensionAnalysis,
    GenerateStrategyRequest,
    StrategySpec,
)

logger = structlog.get_logger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# NT 1.227 API reference — injected into every LLM prompt to prevent API misuse.
# Maintained from real backtest failures across 5 strategies (40+ fix iterations).
# ─────────────────────────────────────────────────────────────────────────────
NT_API_REFERENCE = r"""
CRITICAL — NautilusTrader 1.227 API reference. Follow these rules exactly:

=== CORRECT IMPORTS ===
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.model.data import Bar, BarType         # NOT .bar submodule!
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.enums import OrderSide, OrderType  # OrderType is in enums, NOT model.orders!
from nautilus_trader.model.objects import Money, Price, Quantity

=== DELETED IN 1.227 — NEVER IMPORT THESE ===
nautilus_trader.model.data.bar        → use model.data
nautilus_trader.indicators.ema        → use indicators (flat)
nautilus_trader.indicators.atr        → use indicators (flat)
nautilus_trader.indicators.stochastic → use indicators (flat)
nautilus_trader.indicators.average_true_range → DELETED
nautilus_trader.indicators.exponential_moving_average → DELETED
nautilus_trader.common.factory        → DELETED (ComponentFactory gone)
nautilus_trader.common.message        → DELETED (Message gone)
nautilus_trader.execution.messages    → OrderCancelAll, OrderStatusReport GONE
nautilus_trader.model.orders.OrderType → use model.enums.OrderType
Nonsense                              → DOES NOT EXIST

=== AVAILABLE INDICATORS (flat package) ===
from nautilus_trader.indicators import ExponentialMovingAverage  # (period)
from nautilus_trader.indicators import AverageTrueRange          # (period)
from nautilus_trader.indicators import Stochastics               # (period_k, period_d, slowing)

Stochastics API:
  stoch = Stochastics(k_period, d_period, smoothing)
  stoch.update_raw(high_float, low_float, close_float)  # call each bar
  k = stoch.value_k   # SINGLE FLOAT (latest value), NOT a list!
  d = stoch.value_d   # SINGLE FLOAT (latest value), NOT a list!
  # Check if ready: stoch.value_k is not None and stoch.value_d is not None

ExponentialMovingAverage API:
  ema = ExponentialMovingAverage(period)
  ema.update_raw(price_float)
  val = ema.value    # SINGLE FLOAT, NOT a list!

AverageTrueRange API:
  atr = AverageTrueRange(period)
  atr.update_raw(high_float, low_float, close_float)
  val = atr.value    # SINGLE FLOAT

=== IMPORTANT: Manual indicators PREFERRED ===
NT built-in indicators have unstable APIs across versions. The SAFEST approach
is to implement indicators manually using collections.deque and plain math.
The backtest runner guarantees this will work. See the reference strategy below.

=== StrategyConfig RULES ===
class MyConfig(StrategyConfig, frozen=True):
    instrument_id: str = ""       # MUST be str, NOT Optional[InstrumentId]
    bar_type: str = ""            # MUST be str, NOT Optional[BarType]
    trade_size: float = 100.0     # ALL fields MUST have defaults
    stop_loss_pct: float = 0.05
    take_profit_pct: float = 0.15
    max_drawdown_pct: float = 0.20

=== on_start() MANDATORY CHECKLIST ===
def on_start(self):
    # 1. Convert string config to typed objects
    self._instrument_id = InstrumentId.from_str(self.config.instrument_id)
    self._bar_type = BarType.from_str(self.config.bar_type)
    # 2. Set venue (REQUIRED for portfolio.equity() calls)
    self.venue = self._instrument_id.venue
    # 3. Cache instrument (REQUIRED for order quantity creation)
    self._instrument = self.cache.instrument(self._instrument_id)
    if self._instrument is None:
        raise RuntimeError(f"Instrument not found: {self._instrument_id}")
    # 4. Subscribe to bar data
    self.subscribe_bars(self._bar_type)
    # 5. Initialize watermark for drawdown tracking
    self.high_watermark = 0.0

=== on_bar() PATTERN ===
def on_bar(self, bar: Bar):
    # Always store bar for later reference
    self._last_bar = bar
    # Convert NT types to float for calculations
    high = self._to_float(bar.high)
    low = self._to_float(bar.low)
    close = self._to_float(bar.close)

=== _to_float() — REQUIRED HELPER ===
# Every strategy MUST include this static helper. It converts NT types to float.
# Usage: close = self._to_float(bar.close)
#         equity = self._to_float(self.portfolio.equity(venue=self.venue))
@staticmethod
def _to_float(value) -> float:
    # Convert Money/Price/Quantity/dict to float safely.
    if value is None:
        return 0.0
    if hasattr(value, "as_double"):
        return value.as_double()
    if hasattr(value, "as_decimal"):
        return float(value.as_decimal())
    if isinstance(value, dict):
        return sum(_to_float_static(v) for v in value.values())
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0

=== Portfolio.equity() API ===
# equity() REQUIRES venue argument in NT 1.227
equity_raw = self.portfolio.equity(venue=self.venue)
equity_float = self._to_float(equity_raw)
# IMPORTANT: equity() may return dict or Money — ALWAYS wrap with _to_float()

=== Order Factory API ===
# order_factory.market() — NO exec_inst parameter!
order = self.order_factory.market(
    instrument_id=self._instrument_id,
    order_side=OrderSide.BUY,
    quantity=self._instrument.make_qty(raw_quantity),  # MUST use make_qty!
)
# quantity MUST be a Quantity object, NOT float/int
# Use: self._instrument.make_qty(trade_size / price)

=== Money/Quantity/Price ===
# Money.as_double() -> float  (NOT Money.total — that does not exist!)
# Quantity.from_str(str_value) -> Quantity
# Price(value, precision) -> Price

=== REFERENCE: Minimal working strategy ===
from collections import deque
from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.trading.strategy import Strategy

class ReferenceConfig(StrategyConfig, frozen=True):
    instrument_id: str = ""
    bar_type: str = ""
    trade_size: float = 100.0
    fast_ma: int = 10
    slow_ma: int = 30

class ReferenceStrategy(Strategy):
    def __init__(self, config: ReferenceConfig):
        super().__init__(config)
        self._instrument_id = None
        self._bar_type = None
        self.venue = None
        self._instrument = None
        self._prices = deque(maxlen=config.slow_ma)
        self.high_watermark = 0.0

    def on_start(self):
        self._instrument_id = InstrumentId.from_str(self.config.instrument_id)
        self._bar_type = BarType.from_str(self.config.bar_type)
        self.venue = self._instrument_id.venue
        self._instrument = self.cache.instrument(self._instrument_id)
        if self._instrument is None:
            raise RuntimeError(f"Instrument not found: {self._instrument_id}")
        self.subscribe_bars(self._bar_type)

    # _to_float static helper — converts NT Money/Price/Quantity/dict to float
    @staticmethod
    def _to_float(value) -> float:
        if value is None: return 0.0
        if hasattr(value, "as_double"): return value.as_double()
        if isinstance(value, dict): return sum(ReferenceStrategy._to_float(v) for v in value.values())
        try: return float(value)
        except: return 0.0

    def on_bar(self, bar: Bar):
        close = self._to_float(bar.close)
        self._prices.append(close)
        if len(self._prices) < self.config.slow_ma:
            return
        fast_ma = sum(list(self._prices)[-self.config.fast_ma:]) / self.config.fast_ma
        slow_ma = sum(list(self._prices)[-self.config.slow_ma:]) / self.config.slow_ma
        # ... entry/exit logic using self._instrument.make_qty()

    def on_stop(self):
        if self._instrument_id:
            self.cancel_all_orders(self._instrument_id)
            self.close_all_positions(self._instrument_id)
"""

# ── System prompts ───────────────────────────────────────────────────────

COPY_SYSTEM_PROMPT = """You generate local NautilusTrader strategies for BitgetAgent.

Latency rule:
- This is the slow custom-code path. Be concise.
- Output only Python code. No markdown, no explanations, no fenced blocks.
- Do not include reasoning, prose, README, Playbook manifest, or cloud upload steps.

Code rules (see API reference below for details):
- Generate code for local NautilusTrader 1.227 only.
- Do NOT use getagent SDK, Playbook manifest, cloud APIs, ccxt, requests, httpx, os, subprocess, or exchange clients.
- Do NOT fetch market data inside strategy code; bars are injected by the local runner.
- Output a complete executable Python file only. Never stop mid-class, mid-method, or with unclosed blocks.
- Favor robust, triggerable entry/exit logic over over-filtered setups that never trade.
- Avoid stacking too many simultaneous filters unless the user explicitly asks for very sparse signals.
- Assume the strategy will be validated on BTC/USDT historical bars and should be capable of producing at least one completed trade when the idea itself is tradable.
- StrategyConfig fields MUST be str (not Optional[InstrumentId]) with defaults.
- Implement __init__, on_start (with the 5-step checklist), on_bar, on_stop.
- on_stop must call cancel_all_orders + close_all_positions using the InstrumentId object.
- Prefer manual indicators (deque+math) over NT built-in indicators.
- ALWAYS include _to_float static helper.
- Add English comments for every signal gate and risk check.
"""

SYSTEM_PROMPT = """You generate local NautilusTrader strategies for BitgetAgent.

Latency rule:
- This is the slow custom-code path. Be concise.
- Output only compact JSON: {"strategy_name":"snake_case","dimensions":{...},"strategy_code":"Python code"}
- No markdown. No explanations outside the JSON.

Code rules (see API reference below for details):
- Generate code for local NautilusTrader 1.227 only.
- Do NOT use getagent SDK, Playbook manifest, cloud APIs.
- Do NOT fetch market data; bars are injected by the local runner.
- Output a complete executable Python file only. Never stop mid-class, mid-method, or with unclosed blocks.
- Favor signal logic that can realistically trigger trades on historical data; do not make conditions so strict that the strategy never trades.
- Prefer a small number of strong gates over many stacked confirmations unless the user explicitly requires sparse execution.
- StrategyConfig fields MUST be str type with defaults (not Optional[InstrumentId]).
- on_start MUST follow the 5-step checklist: convert IDs, set venue, cache instrument, subscribe.
- Prefer manual indicators (deque+math) over NT built-in indicators.
- ALWAYS include _to_float static helper for converting Money/Price/Quantity to float.
- ALL config fields MUST have defaults. Required fields after optional ones will crash.
- NEVER import from: model.data.bar, indicators.ema, indicators.atr, common.factory, common.message.
- NEVER use: Nonsense, ComponentFactory, OrderCancelAll, OrderStatusReport, exec_inst.
- Money uses .as_double() not .total. Stochastics.value_k is a float, not a list.
- Portfolio.equity(venue=...) requires venue argument.
- order_factory.market() does NOT accept exec_inst; quantity must be Quantity object.
"""


# ── Legacy pattern matchers (kept for template fallback) ─────────────────

EMA_BULLISH_PATTERN = re.compile(
    r"ema\s*(\d+)\s*>\s*ema\s*(\d+)|均线\s*(\d+)\s*>\s*均线\s*(\d+)",
    re.IGNORECASE,
)
EMA_BEARISH_PATTERN = re.compile(
    r"ema\s*(\d+)\s*<\s*ema\s*(\d+)|均线\s*(\d+)\s*<\s*均线\s*(\d+)",
    re.IGNORECASE,
)


class StrategyGenerator:
    """Generates NautilusTrader strategies from natural language using LLM."""

    def __init__(self, llm_service: Any = None) -> None:
        self._llm = llm_service

    @staticmethod
    def _get_nt_api_reference() -> str:
        """Return the full NT 1.227 API reference for injection into prompts."""
        return NT_API_REFERENCE

    @staticmethod
    def _get_nt_version_hint() -> str:
        """Get installed NautilusTrader version as a prompt hint."""
        try:
            import nautilus_trader
            return f"\nInstalled nautilus_trader version: {nautilus_trader.__version__}. Use APIs compatible with this version.\n"
        except Exception:
            return ""

    def _get_llm(self) -> Any:
        """Lazy-load LLMService to avoid import errors when not available."""
        if self._llm is not None:
            return self._llm
        try:
            from bitget_agent.llm.service import LLMService
            self._llm = LLMService.from_settings()
        except Exception as e:
            logger.warning("LLMService unavailable", error=str(e))
            self._llm = None
        return self._llm

    async def generate_llm(self, description: str) -> StrategySpec:
        """Generate strategy using LLM (runs in server's native async context)."""
        dimensions = self._extract_dimensions(description)
        llm = self._get_llm()

        if llm is not None:
            try:
                logger.info("Calling LLM for strategy generation")
                result = await self._generate_via_llm(llm, description)
                if result:
                    code = result.get("strategy_code", "")
                    llm_dims = result.get("dimensions", {})
                    dimensions = DimensionAnalysis(
                        perception={**dimensions.perception, **llm_dims.get("perception", {})},
                        decision={**dimensions.decision, **llm_dims.get("decision", {})},
                        execution={**dimensions.execution, **llm_dims.get("execution", {})},
                        risk={**dimensions.risk, **llm_dims.get("risk", {})},
                    )
                    if code:
                        return StrategySpec(
                            name=result.get("strategy_name", self._derive_name(description)),
                            description=description,
                            symbol=dimensions.perception.get("symbol", "BTC/USDT"),
                            timeframe=dimensions.perception.get("timeframe", "4h"),
                            dimensions=dimensions,
                            strategy_code=code,
                        )
            except Exception as e:
                logger.error("LLM generation failed", error=str(e))
                raise
        else:
            logger.error("LLM service unavailable")
            raise RuntimeError("LLM service unavailable — check DeepSeek API key")

    async def generate(self, request: GenerateStrategyRequest) -> StrategySpec:
        """Generate a strategy from natural language via LLM.

        There is NO template fallback — LLM generation is the only path.
        This ensures strategies are always generated against the current NT API.
        """
        return await self.generate_llm(request.description)

    async def _generate_via_llm(self, llm: Any, description: str) -> dict[str, Any] | None:
        """Call LLM to generate complete strategy code with API reference injected."""
        # Build system prompt: base prompt + version hint + full API reference
        system_prompt = (
            SYSTEM_PROMPT
            + self._get_nt_version_hint()
            + "\n"
            + self._get_nt_api_reference()
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Create a NautilusTrader strategy for:\n{description}"},
        ]
        response = await llm.chat(messages, max_tokens=8192)
        content = response.get("content", "") if isinstance(response, dict) else str(response)

        logger.debug("LLM strategy response received", length=len(content))
        # DeepSeek v4-pro puts output in reasoning_content, not content
        if not content:
            reasoning = response.get("reasoning_content", "") if isinstance(response, dict) else ""
            if reasoning:
                content = reasoning
                logger.info("Using reasoning_content as LLM output", length=len(content))

        # Try JSON extraction first
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group(1))
                name = data.get("strategy_name", "")
                if not name or len(name) <= 2 or name.isdigit():
                    name = self._derive_name(description)
                    data["strategy_name"] = name
                logger.info("LLM strategy generated via JSON", name=name)
                return data
            except json.JSONDecodeError:
                pass

        # Try parsing whole response as JSON
        try:
            data = json.loads(content)
            return data
        except json.JSONDecodeError:
            pass

        # Try extracting Python code block directly
        code_match = re.search(r'```python\s*(.*?)\s*```', content, re.DOTALL)
        if code_match:
            code = code_match.group(1).strip()
            if 'class ' in code and 'Strategy' in code:
                logger.info("LLM strategy generated via code block", length=len(code))
                return {"strategy_code": code}

        # If response contains substantial Python code, extract it
        if 'from nautilus_trader' in content and 'class ' in content and 'Strategy' in content:
            lines = content.split('\n')
            code_lines = []
            in_code = False
            for line in lines:
                if any(line.startswith(p) for p in ('from ', 'import ', 'class ', '    ', 'def ')):
                    in_code = True
                if in_code:
                    code_lines.append(line)
            if code_lines:
                code = '\n'.join(code_lines).strip()
                if 'class ' in code and 'Strategy' in code:
                    logger.info("LLM strategy extracted from mixed response", length=len(code))
                    return {"strategy_code": code}

        logger.warning("Could not parse LLM response", preview=content[:200])
        return None

    # ── Dimension extraction (lightweight, used for asking questions) ──

    def _extract_dimensions(self, description: str) -> DimensionAnalysis:
        """Lightweight pattern-based dimension extraction for quick analysis."""
        lower = description.lower()
        perception: dict[str, Any] = {}
        decision: dict[str, Any] = {}
        execution: dict[str, Any] = {}
        risk: dict[str, Any] = {}

        # Symbol
        for pat in [r'([A-Z]{2,6})/(USDT|USDC|USD)', r'BTC', r'ETH']:
            m = re.search(pat, description)
            if m:
                s = m.group(0)
                if "/" not in s and s in ("BTC", "ETH"):
                    s = f"{s}/USDT"
                perception["symbol"] = s
                break
        if "symbol" not in perception:
            perception["symbol"] = "BTC/USDT"

        # Timeframe
        tf_map = {r'(\d+)h': lambda m: f'{m.group(1)}h', r'(\d+)m': lambda m: f'{m.group(1)}m',
                  r'(\d+)d': lambda m: f'{m.group(1)}d', r'(\d+)w': lambda m: f'{m.group(1)}w',
                  r'(\d+)小时': lambda m: f'{m.group(1)}h', r'(\d+)分钟': lambda m: f'{m.group(1)}m',
                  r'(\d+)日线': lambda m: f'{m.group(1)}d', r'(\d+)周线': lambda m: f'{m.group(1)}w',
                  r'小时线': lambda _: '1h', r'日线': lambda _: '1d', r'4h': lambda _: '4h'}
        for pat, fn in tf_map.items():
            m = re.search(pat, lower)
            if m:
                perception["timeframe"] = fn(m)
                break
        if "timeframe" not in perception:
            perception["timeframe"] = "4h"

        # Indicators
        indicators: list[str] = []
        for pat in [r'(?:ATR|atr).*?(\d+)', r'(?:ADX|adx).*?(\d+)', r'(?:EMA|ema|MA|ma|SMA|sma)\s*\(?(\d+)\)?',
                    r'(?:RSI|rsi)\s*\(?(\d+)\)?', r'(?:布林|bollinger).*?(\d+)']:
            for m in re.finditer(pat, description):
                indicators.append(f"{m.group(0).lower().replace(' ','_')[:20]}")
        for kw in ['成交量', 'volume', '量比', '波动率', '海龟', 'turtle', 'donchian', '吊灯', 'chandelier']:
            if kw in lower:
                indicators.append(kw)
        if indicators:
            perception["indicators"] = indicators[:8]

        # Decision
        entry: list[str] = []
        exit_c: list[str] = []

        price_threshold = self._extract_price_threshold(description)
        if price_threshold is not None:
            entry.append("price_above_threshold")
            decision["price_threshold"] = str(price_threshold)

        if EMA_BULLISH_PATTERN.search(description):
            entry.append("ema_bullish_alignment")
        if EMA_BEARISH_PATTERN.search(description):
            entry.append("ema_bearish_alignment")

        for kw, tag in [('上穿|金叉|cross.*above', 'cross_above'), ('下穿|死叉|cross.*below', 'cross_below'),
                         ('突破|breakout|海龟|turtle|donchian', 'breakout'), ('做多|开多|long|buy', 'long_signal'),
                         ('做空|开空|short|sell', 'short_signal'), ('平仓|离场|exit|close', 'close_signal'),
                         ('吊灯|chandelier|跟踪止损|trailing.*stop', 'trailing_stop')]:
            if re.search(kw, lower):
                if 'exit' in tag or 'close' in tag or 'trailing' in tag:
                    exit_c.append(tag)
                else:
                    entry.append(tag)
        if entry:
            decision["entry_conditions"] = entry
        if exit_c:
            decision["exit_conditions"] = exit_c

        # Execution
        execution["order_type"] = "limit" if re.search(r'(限价|limit)', lower) else "market"
        execution["position_side"] = "both" if re.search(r'(双向|做空|short|开空)', lower) else "long"

        # Risk
        risk_extractors = {
            "stop_loss_pct": ["止损", "stop loss", "stop-loss"],
            "take_profit_pct": ["止盈", "take profit", "take-profit"],
            "position_size": ["仓位", "position size", "position-size"],
            "max_drawdown_pct": ["最大回撤", "回撤", "drawdown"],
        }
        for key, keywords in risk_extractors.items():
            value = self._extract_percentage_value(lower, keywords)
            if value is not None:
                risk[key] = value

        # Reasonable defaults
        risk.setdefault("stop_loss_pct", "0.05")
        risk.setdefault("take_profit_pct", "0.15")
        risk.setdefault("position_size", "0.10")
        risk.setdefault("max_drawdown_pct", "0.20")

        return DimensionAnalysis(
            perception=perception,
            decision=decision,
            execution=execution,
            risk=risk,
        )

    # ── Helpers ──

    def _derive_name(self, description: str) -> str:
        """Derive ASCII-safe strategy name."""
        # Extract English/alphanumeric parts, skip Chinese-only names
        en_match = re.search(r'[A-Za-z0-9/]+', description)
        if en_match:
            name = en_match.group(0).replace('/', '_').lower()
            return name[:40] or "custom_strategy"
        # Fallback: hash-based name
        import hashlib
        return "strategy_" + hashlib.sha256(description.encode()).hexdigest()[:8]

    @staticmethod
    def _extract_price_threshold(description: str) -> float | None:
        lowered = description.lower()
        anchors = [
            "价格大于", "价格高于", "价格超过", "price >", "price above",
            "close >", "close above", "收盘价大于", "k >",
        ]
        for anchor in anchors:
            index = lowered.find(anchor)
            if index < 0:
                continue
            token = StrategyGenerator._extract_number_token(
                description[index + len(anchor): index + len(anchor) + 16]
            )
            if token is None:
                continue
            return token
        return None

    @staticmethod
    def _extract_percentage_value(text: str, keywords: list[str]) -> str | None:
        for keyword in keywords:
            index = text.find(keyword)
            if index < 0:
                continue
            token = StrategyGenerator._extract_number_token(
                text[index + len(keyword): index + len(keyword) + 16]
            )
            if token is None:
                continue
            normalized = token / 100 if token > 1 else token
            return str(normalized)
        return None

    @staticmethod
    def _extract_number_token(text: str) -> float | None:
        match = re.search(r"(\d+(?:\.\d+)?)([kK]?)", text)
        if not match:
            return None
        value = float(match.group(1))
        if match.group(2):
            value *= 1000.0
        return value
