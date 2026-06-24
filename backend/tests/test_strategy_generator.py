import json

import pytest

from bitget_agent.services.trading.strategy_generator import StrategyGenerator
from bitget_agent.services.trading.types import GenerateStrategyRequest


class RecordingLLM:
    def __init__(self, payload: dict | None = None) -> None:
        self.calls: list[list[dict[str, str]]] = []
        self.payload = payload or {}

    async def chat(self, messages: list[dict[str, str]], **kwargs) -> dict[str, str]:
        self.calls.append(messages)
        return {"content": json.dumps(self.payload)}


@pytest.mark.asyncio
async def test_generate_llm_calls_llm_for_all_strategies() -> None:
    """All strategies go through LLM — no template fallback."""
    custom_code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy

class TestConfig(StrategyConfig):
    instrument_id: str = ""
    bar_type: str = ""

class TestStrategy(Strategy):
    def on_start(self) -> None:
        pass
    def on_bar(self, bar) -> None:
        pass
    def on_stop(self) -> None:
        pass
""".strip()
    llm = RecordingLLM(
        {
            "strategy_name": "test_strategy",
            "dimensions": {
                "perception": {"symbol": "BTC/USDT", "timeframe": "4h"},
                "decision": {"entry_conditions": ["cross_above", "cross_below"]},
                "execution": {"order_type": "market", "position_side": "both"},
                "risk": {"stop_loss_pct": "0.05", "take_profit_pct": "0.10"},
            },
            "strategy_code": custom_code,
        }
    )
    generator = StrategyGenerator(llm_service=llm)

    spec = await generator.generate_llm(
        "BTC/USDT 4h EMA 12/26 crossover, go long when EMA crosses above, "
        "go short when EMA crosses below, stop loss 5%, take profit 10%."
    )

    # Must have called LLM — no template fallback
    assert len(llm.calls) == 1
    assert spec.name == "test_strategy"
    assert spec.strategy_code == custom_code

    # Verify API reference is injected into the system prompt
    system_prompt = llm.calls[0][0]["content"]
    assert "Do NOT use getagent SDK" in system_prompt
    assert "Do NOT fetch market data" in system_prompt
    assert "portfolio.equity(venue=self.venue)" in system_prompt
    assert "nautilus_trader.model.data import Bar, BarType" in system_prompt


@pytest.mark.asyncio
async def test_generate_llm_handles_unsupported_description() -> None:
    """LLM handles any description — no 'supported' vs 'unsupported' distinction."""
    custom_code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy

class CustomFlowConfig(StrategyConfig):
    pass

class CustomFlow(Strategy):
    def on_start(self) -> None:
        pass
    def on_bar(self, bar) -> None:
        pass
    def on_stop(self) -> None:
        pass
""".strip()
    llm = RecordingLLM(
        {
            "strategy_name": "custom_flow",
            "dimensions": {
                "perception": {"symbol": "BTC/USDT", "timeframe": "1h"},
                "decision": {"entry_conditions": ["order_book_imbalance"]},
                "execution": {"order_type": "market", "position_side": "both"},
                "risk": {"stop_loss_pct": "0.05", "take_profit_pct": "0.15"},
            },
            "strategy_code": custom_code,
        }
    )
    generator = StrategyGenerator(llm_service=llm)

    spec = await generator.generate_llm(
        "BTC strategy using order book imbalance, funding rate divergence, "
        "and liquidation heatmap pressure to decide entries."
    )

    assert len(llm.calls) == 1
    assert spec.name == "custom_flow"
    assert spec.strategy_code == custom_code
    system_prompt = llm.calls[0][0]["content"]
    assert "Do NOT use getagent SDK" in system_prompt


def test_extract_dimensions_supports_price_filter_and_ema_alignment() -> None:
    generator = StrategyGenerator()

    dimensions = generator._extract_dimensions(
        "BTC/USDT 4小时，价格大于20000时，EMA20 > EMA60，做多，止损2%，止盈15%，最大回撤3%"
    )

    assert dimensions.perception["symbol"] == "BTC/USDT"
    assert dimensions.perception["timeframe"] == "4h"
    assert "ema20" in dimensions.perception["indicators"]
    assert "ema60" in dimensions.perception["indicators"]
    assert dimensions.decision["entry_conditions"] == [
        "price_above_threshold",
        "ema_bullish_alignment",
        "long_signal",
    ]
    # price_threshold is stored as str(float) — accept both formats
    assert float(dimensions.decision["price_threshold"]) == 20000.0
    assert dimensions.risk["stop_loss_pct"] == "0.02"
    assert dimensions.risk["take_profit_pct"] == "0.15"
    assert dimensions.risk["max_drawdown_pct"] == "0.03"


@pytest.mark.asyncio
async def test_generate_delegates_to_generate_llm() -> None:
    """generate() now delegates to generate_llm() — no template path."""
    custom_code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy

class QuickConfig(StrategyConfig):
    instrument_id: str = ""
    bar_type: str = ""

class QuickStrategy(Strategy):
    def on_start(self) -> None: pass
    def on_bar(self, bar) -> None: pass
    def on_stop(self) -> None: pass
""".strip()
    llm = RecordingLLM(
        {
            "strategy_name": "quick_ma",
            "dimensions": {},
            "strategy_code": custom_code,
        }
    )
    generator = StrategyGenerator(llm_service=llm)

    spec = await generator.generate(GenerateStrategyRequest(description="moving average crossover"))

    assert len(llm.calls) == 1
    assert "QuickConfig" in spec.strategy_code
    assert "QuickStrategy" in spec.strategy_code
