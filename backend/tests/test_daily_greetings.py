"""Unit tests for daily empty-state greeting parsing and locale defaults."""

from __future__ import annotations

import json

import pytest

from bitget_agent.services.chat import daily_greetings as dg


def test_normalize_greeting_locale() -> None:
    assert dg.normalize_greeting_locale("zh-CN") == "zh-CN"
    assert dg.normalize_greeting_locale("zh") == "zh-CN"
    assert dg.normalize_greeting_locale("en-US") == "en-US"
    assert dg.normalize_greeting_locale(None) == "en-US"


def test_default_greetings_len_10() -> None:
    assert len(dg.default_greetings("zh-CN")) == 10
    assert len(dg.default_greetings("en-US")) == 10


def test_default_greetings_match_crypto_agent_positioning() -> None:
    zh_text = "\n".join(dg.default_greetings("zh-CN"))
    en_text = "\n".join(dg.default_greetings("en-US")).lower()

    for keyword in ["市场", "策略", "风控"]:
        assert keyword in zh_text

    for keyword in ["market", "strategy", "risk"]:
        assert keyword in en_text



@pytest.mark.parametrize(
    "raw",
    [
        json.dumps([f"line {i}" for i in range(10)]),
        "```json\n" + json.dumps([f"x{i}" for i in range(10)]) + "\n```",
        'noise before ' + json.dumps([f"row{i}" for i in range(10)]) + ' trailing',
    ],
)
def test_parse_greeting_json_accepts(raw: str) -> None:
    out = dg._parse_greeting_json(raw)
    assert out is not None
    assert len(out) == 10


def test_parse_greeting_json_rejects_short() -> None:
    assert dg._parse_greeting_json(json.dumps(["only", "two"])) is None


@pytest.mark.asyncio
async def test_get_daily_greetings_without_llm_uses_defaults() -> None:
    day, lines = await dg.get_daily_greetings_for_locale(None, "zh-CN")
    assert day == dg._utc_day()
    assert lines == dg.default_greetings("zh-CN")
