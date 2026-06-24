"""Daily rotating greetings via tier-2 LLM (cached per locale, UTC day).

Covers empty-state chat hero welcome lines (10 per day).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone

from typing import TYPE_CHECKING

from bitget_agent.exceptions.llm import LLMServiceError
from bitget_agent.llm import ChatMessage
from bitget_agent.llm import MessageRole as LLMMessageRole

if TYPE_CHECKING:
    from bitget_agent.llm.service import LLMService

logger = logging.getLogger(__name__)

_CACHE_LOCK = asyncio.Lock()
_CACHE: dict[str, tuple[str, list[str]]] = {}

_GREETING_SYSTEM = """You write short welcome lines for an AI assistant's empty chat screen.
Tone: warm, witty, lightly playful — clever wordplay or gentle humor is welcome; still safe for work
(no slurs, no harassment, no medical/legal certainty claims). Invite the user to start a task or chat.

Rules:
- Output ONLY a JSON array of exactly 10 strings, no markdown fences, no keys, no commentary.
- Each string is one line (question, invitation, or quip), max 72 characters.
- Match the requested UI language exactly (Simplified Chinese or English as specified).
- Lines must be clearly distinct; at most one tasteful emoji per line (often zero is fine).
- No quotes around the array; valid JSON only."""


def _utc_day() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def normalize_greeting_locale(locale: str | None) -> str:
    raw = (locale or "en-US").strip().replace("_", "-")
    low = raw.lower()
    if low.startswith("zh"):
        return "zh-CN"
    return "en-US"


def default_greetings(locale: str) -> list[str]:
    if locale == "zh-CN":
        return [
            "今天盯盘，还是让 Agent 先巡一圈市场、资金费率和风险敞口？",
            "行情在动，情绪也在动。给我一个交易想法，我先帮你拆风险。",
            "想做趋势、套利、网格，还是先让策略过一遍回测和风控？",
            "把币种、周期和偏好告诉我，我来协助感知市场、判断机会、控制回撤。",
            "市场不会等人，但我们可以先把入场、止损、仓位和退出规则写清楚。",
            "今天适合进攻还是防守？我可以先看信号，再给策略留刹车。",
            "别急着下单，先让 Agent 看看波动、流动性、相关性和风险边界。",
            "给我一个标的，我从行情、指标、资金面和策略逻辑一起看。",
            "策略可以大胆，风控必须冷静。今天我们先检查哪一层？",
            "从市场扫描到执行计划，再到仓位管理，我可以陪你把交易闭环跑顺。",
        ]
    return [
        "Should I scan the market, funding, and open risk before your next move?",
        "Markets move fast. Bring a trade idea; I'll help unpack the risk.",
        "Trend, arbitrage, or grid today? Let's test the strategy before execution.",
        "Give me the asset, timeframe, and bias; I'll map signals and drawdowns.",
        "Before any order, let's define entry, stop, sizing, and exit logic.",
        "Attack or defend today? I can read signals while keeping risk brakes on.",
        "Let the Agent inspect volatility, liquidity, correlation, and risk limits.",
        "Name a market; I'll weigh price action, indicators, flows, and strategy.",
        "A strategy can be bold. Risk control has to stay calm.",
        "From market scan to execution plan, let's keep the trading loop disciplined.",
    ]


def _sanitize_line(s: object) -> str | None:
    if not isinstance(s, str):
        return None
    text = " ".join(s.split())
    text = text.strip()
    if len(text) < 2:
        return None
    if len(text) > 120:
        text = text[:120].rstrip()
    return text


def _parse_greeting_json(raw: str) -> list[str] | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        m = re.search(r"\[[\s\S]*\]", text)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except (TypeError, ValueError):
            return None
    if not isinstance(data, list):
        return None
    out: list[str] = []
    for item in data:
        line = _sanitize_line(item)
        if line:
            out.append(line)
        if len(out) >= 10:
            break
    if len(out) < 10:
        return None
    return out


async def _generate_with_llm(llm: LLMService, locale: str, day: str) -> list[str] | None:
    lang_hint = "Simplified Chinese (zh-CN)" if locale == "zh-CN" else "English (en-US)"
    user_msg = (
        f"Calendar day (UTC): {day}.\n"
        f"UI language: {lang_hint}.\n"
        "Return the JSON array now."
    )
    messages = [
        ChatMessage(role=LLMMessageRole.SYSTEM, content=_GREETING_SYSTEM),
        ChatMessage(role=LLMMessageRole.USER, content=user_msg),
    ]
    try:
        response = await llm.complete(
            messages,
            task="fast",
            temperature=0.85,
            max_tokens=512,
            tool_choice="none",
        )
    except LLMServiceError:
        logger.debug("daily_greetings_llm_failed", exc_info=True)
        return None
    except Exception:
        logger.debug("daily_greetings_llm_unexpected", exc_info=True)
        return None
    return _parse_greeting_json(response.content or "")


async def get_daily_greetings_for_locale(llm: LLMService | None, locale: str) -> tuple[str, list[str]]:
    """Return ``(utc_date_iso, greetings_10)`` using cache and optional LLM."""
    norm = normalize_greeting_locale(locale)
    day = _utc_day()
    async with _CACHE_LOCK:
        hit = _CACHE.get(norm)
        if hit and hit[0] == day:
            return day, list(hit[1])
    base = default_greetings(norm)
    generated: list[str] | None = None
    if llm is not None:
        generated = await _generate_with_llm(llm, norm, day)
    merged = generated if generated else base
    async with _CACHE_LOCK:
        hit = _CACHE.get(norm)
        if hit and hit[0] == day:
            return day, list(hit[1])
        _CACHE[norm] = (day, merged)
        logger.info("daily_greetings_cached locale=%s day=%s source=%s", norm, day, "llm" if generated else "default")
    return day, list(merged)
