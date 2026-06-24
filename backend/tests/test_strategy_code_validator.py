from bitget_agent.services.trading.strategy_code_validator import StrategyCodeValidator


VALID_CODE = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.model.data import Bar


class DemoConfig(StrategyConfig, frozen=True):
    instrument_id: str = ""
    bar_type: str = ""


class DemoStrategy(Strategy):
    def __init__(self, config: DemoConfig):
        super().__init__(config)

    def on_start(self):
        pass

    def on_bar(self, bar: Bar):
        pass

    def on_stop(self):
        pass
"""


def test_validator_accepts_complete_strategy_code() -> None:
    result = StrategyCodeValidator().validate(VALID_CODE)
    assert result.valid is True
    assert result.syntax_ok is True
    assert result.required_structure_ok is True
    assert result.errors == []


def test_validator_rejects_truncated_python_code() -> None:
    result = StrategyCodeValidator().validate(
        "class DemoStrategy(Strategy):\n    def on_start(self)\n"
    )
    assert result.valid is False
    assert result.syntax_ok is False
    assert any("syntax" in error.lower() for error in result.errors)


def test_validator_rejects_code_missing_required_methods() -> None:
    code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.trading.strategy import Strategy

class DemoConfig(StrategyConfig, frozen=True):
    instrument_id: str = ""
    bar_type: str = ""

class DemoStrategy(Strategy):
    def __init__(self, config: DemoConfig):
        super().__init__(config)
"""
    result = StrategyCodeValidator().validate(code)
    assert result.valid is False
    assert result.syntax_ok is True
    assert result.required_structure_ok is False
    assert any("on_bar" in error for error in result.errors)


def test_validator_accepts_python_code_wrapped_in_markdown_fence() -> None:
    fenced_code = f"```python\n{VALID_CODE.strip()}\n```"
    result = StrategyCodeValidator().validate(fenced_code)
    assert result.valid is True
    assert result.syntax_ok is True
    assert result.required_structure_ok is True
