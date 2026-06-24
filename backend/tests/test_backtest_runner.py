import json

import pandas as pd

from bitget_agent.services.trading.backtest_runner import BacktestRunner


def test_extract_strategy_config_schema_from_strategy_config_class() -> None:
    code = """
from nautilus_trader.config import StrategyConfig

class DemoConfig(StrategyConfig):
    instrument_id = None
    fast_period: int = 12
    slow_period: int = 26
    trade_size: str = "0.01"
    use_filter: bool = True
""".strip()

    schema = BacktestRunner.extract_strategy_config_schema(code)

    assert schema["config_class"] == "DemoConfig"
    assert schema["strategy_config"] == {
        "fast_period": 12,
        "slow_period": 26,
        "trade_size": "0.01",
        "use_filter": True,
    }
    assert schema["user_config_schema"]["fast_period"]["type"] == "integer"
    assert schema["user_config_schema"]["trade_size"]["type"] == "string"
    assert schema["user_config_schema"]["use_filter"]["type"] == "boolean"
    assert "instrument_id" not in schema["user_config_schema"]
    assert "fast_period: 12" in schema["yaml"]


def test_execute_strategy_code_calls_python_entrypoint() -> None:
    code = """
def run(context):
    cfg = context["strategy_config"]
    rows = context["bars"]
    return {
        "return_pct": cfg["fast_period"] + len(rows),
        "max_drawdown_pct": 1.5,
        "total_trades": 2,
        "final_equity": context["initial_capital"] + 7,
    }
""".strip()
    df = pd.DataFrame(
        [
            {
                "timestamp": pd.Timestamp("2026-01-01"),
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            },
            {
                "timestamp": pd.Timestamp("2026-01-02"),
                "open": 1.5,
                "high": 2.5,
                "low": 1.0,
                "close": 2.0,
                "volume": 11.0,
            },
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={"fast_period": 40},
        initial_capital=1000.0,
        trade_size="0.01",
    )

    assert metrics["return_pct"] == 42
    assert metrics["max_drawdown_pct"] == 1.5
    assert metrics["total_trades"] == 2
    assert metrics["final_equity"] == 1007.0
    assert metrics["execution_mode"] == "python_entrypoint"


def test_strategy_config_overrides_are_validated_and_merged() -> None:
    code = """
from nautilus_trader.config import StrategyConfig

class DemoConfig(StrategyConfig):
    fast_period: int = 12
    trade_size: str = "0.01"
""".strip()

    merged = BacktestRunner.build_strategy_config(
        code,
        {"fast_period": "20", "trade_size": "0.02", "unknown": 99},
    )

    assert merged == {"fast_period": 20, "trade_size": "0.02"}
    json.dumps(merged)


def test_execute_strategy_code_replays_strategy_class_without_script_entrypoint() -> None:
    code = """
from decimal import Decimal

from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.objects import Quantity
from nautilus_trader.trading.strategy import Strategy


class DemoConfig(StrategyConfig):
    instrument_id: str = ""
    bar_type: str = ""
    fast_period: int = 1
    slow_period: int = 2
    trade_size: str = "1.000000"


class DemoStrategy(Strategy):
    def __init__(self, config: DemoConfig) -> None:
        super().__init__(config)
        self.cfg = config
        self._closes = []
        self._prev_diff = None
        self._position = "NONE"
        self._instrument_id = None

    def on_start(self) -> None:
        self._instrument_id = InstrumentId.from_str(self.cfg.instrument_id)
        self.subscribe_bars(BarType.from_str(self.cfg.bar_type))

    def on_bar(self, bar: Bar) -> None:
        close = float(bar.close)
        self._closes.append(close)
        if len(self._closes) < 3:
            return
        fast = self._closes[-1]
        slow = sum(self._closes[-2:]) / 2
        diff = fast - slow
        if self._prev_diff is None:
            self._prev_diff = diff
            if diff > 0 and self._position == "NONE":
                qty = Quantity(Decimal(self.cfg.trade_size), 6)
                self.submit_order(self.order_factory.market(self._instrument_id, OrderSide.BUY, qty, TimeInForce.GTC))
                self._position = "LONG"
            return
        cross_up = self._prev_diff <= 0 < diff
        cross_down = self._prev_diff >= 0 > diff
        self._prev_diff = diff
        qty = Quantity(Decimal(self.cfg.trade_size), 6)
        if self._position == "NONE" and cross_up:
            self.submit_order(self.order_factory.market(self._instrument_id, OrderSide.BUY, qty, TimeInForce.GTC))
            self._position = "LONG"
        elif self._position == "LONG" and cross_down:
            self.submit_order(self.order_factory.market(self._instrument_id, OrderSide.SELL, qty, TimeInForce.GTC))
            self._position = "NONE"

    def on_stop(self) -> None:
        pass
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-02"), "open": 9.0, "high": 9.0, "low": 9.0, "close": 9.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-03"), "open": 11.0, "high": 11.0, "low": 11.0, "close": 11.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-04"), "open": 12.0, "high": 12.0, "low": 12.0, "close": 12.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={"fast_period": 1, "slow_period": 2, "trade_size": "1.000000"},
        initial_capital=1000.0,
        trade_size="1.000000",
    )

    assert metrics["execution_mode"] == "nautilus_backtest_engine"
    assert metrics["total_trades"] == 0
    assert metrics["final_equity"] < 1000.0


def test_execute_strategy_code_replays_strategy_subclass_without_strategy_suffix() -> None:
    code = """
from decimal import Decimal

from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.objects import Quantity
from nautilus_trader.trading.strategy import Strategy


class BtcConfig(StrategyConfig):
    instrument_id: str = ""
    bar_type: str = ""
    trade_size: str = "1.000000"


class Btc(Strategy):
    def __init__(self, config: BtcConfig) -> None:
        super().__init__(config)
        self.cfg = config
        self._seen = 0
        self._instrument_id = None

    def on_start(self) -> None:
        self._instrument_id = InstrumentId.from_str(self.cfg.instrument_id)
        self.subscribe_bars(BarType.from_str(self.cfg.bar_type))

    def on_bar(self, bar: Bar) -> None:
        self._seen += 1
        if self._seen == 2:
            qty = Quantity(Decimal(self.cfg.trade_size), 6)
            self.submit_order(self.order_factory.market(self._instrument_id, OrderSide.BUY, qty, TimeInForce.GTC))
        elif self._seen == 3:
            qty = Quantity(Decimal(self.cfg.trade_size), 6)
            self.submit_order(self.order_factory.market(self._instrument_id, OrderSide.SELL, qty, TimeInForce.GTC))
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-02"), "open": 11.0, "high": 11.0, "low": 11.0, "close": 11.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-03"), "open": 12.0, "high": 12.0, "low": 12.0, "close": 12.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={"trade_size": "1.000000"},
        initial_capital=1000.0,
        trade_size="1.000000",
    )

    assert metrics["execution_mode"] == "nautilus_backtest_engine"
    assert metrics["total_trades"] == 1
    assert metrics["final_equity"] > 1000.0


def test_execute_strategy_code_supports_nautilus_core_imports() -> None:
    code = """
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.core.data import Data

def run(context):
    marker = UUID4()
    payload = Data()
    return {
        "total_trades": 1 if payload is not None else 0,
        "final_equity": context["initial_capital"] + (1 if marker else 0),
    }
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={},
        initial_capital=1000.0,
        trade_size="1",
    )

    assert metrics["execution_mode"] == "python_entrypoint"
    assert metrics["total_trades"] == 1
    assert metrics["final_equity"] == 1001.0


def test_execute_strategy_code_surfaces_real_nautilus_logger_errors() -> None:
    code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.data import Bar
from nautilus_trader.trading.strategy import Strategy


class DemoConfig(StrategyConfig):
    trade_size: str = "1"


class DemoStrategy(Strategy):
    def __init__(self, config: DemoConfig) -> None:
        super().__init__(config)
        self._seen = 0

    def on_start(self) -> None:
        self.log.warning("started")
        self.logger.info("ready")

    def on_bar(self, bar: Bar) -> None:
        self._seen += 1

    def on_stop(self) -> None:
        self.log.info("stopped")
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-02"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={"trade_size": "1"},
        initial_capital=1000.0,
        trade_size="1",
    )

    assert metrics["execution_mode"] == "strategy_code_fallback"
    assert metrics["total_trades"] == 0
    assert metrics["final_equity"] == 1000.0
    assert "logger" in (metrics["execution_warning"] or "")


def test_execute_strategy_code_runs_real_nautilus_engine_for_strategy_class() -> None:
    code = """
from decimal import Decimal

from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy


class DemoConfig(StrategyConfig):
    instrument_id: str = ""
    bar_type: str = ""
    trade_size: str = "0.010000"


class DemoStrategy(Strategy):
    def __init__(self, config: DemoConfig) -> None:
        super().__init__(config)
        self._seen = 0
        self._instrument_id = None

    def on_start(self) -> None:
        self._instrument_id = InstrumentId.from_str(self.config.instrument_id)
        self.subscribe_bars(BarType.from_str(self.config.bar_type))

    def on_bar(self, bar: Bar) -> None:
        self._seen += 1
        instrument = self.cache.instrument(self._instrument_id)
        if self._seen == 2:
            qty = instrument.make_qty(float(self.config.trade_size))
            self.submit_order(
                self.order_factory.market(
                    self._instrument_id,
                    OrderSide.BUY,
                    qty,
                    TimeInForce.GTC,
                )
            )
        elif self._seen == 3:
            self.close_all_positions(self._instrument_id)

    def on_stop(self) -> None:
        pass
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 100.0, "high": 110.0, "low": 90.0, "close": 100.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-02"), "open": 100.0, "high": 111.0, "low": 99.0, "close": 110.0, "volume": 1.0},
            {"timestamp": pd.Timestamp("2026-01-03"), "open": 110.0, "high": 115.0, "low": 105.0, "close": 114.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={"trade_size": "0.010000"},
        initial_capital=1000.0,
        trade_size="0.010000",
    )

    assert metrics["execution_mode"] == "nautilus_backtest_engine"
    assert metrics.get("execution_warning") in (None, "")
    assert metrics["total_trades"] >= 1
    assert metrics["final_equity"] > 1000.0


def test_execute_strategy_code_supports_instrument_id_construction_variants() -> None:
    code = """
from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue


class DemoConfig(StrategyConfig):
    instrument_id = None


def run(context):
    via_from_str = InstrumentId.from_str("BTCUSDT.BITGET")
    via_symbol_kw = InstrumentId(symbol=Symbol("BTCUSDT"), venue=Venue("BITGET"))
    via_plain = InstrumentId(Symbol("BTCUSDT"), Venue("BITGET"))
    return {
        "total_trades": 1,
        "final_equity": context["initial_capital"] + (
            1 if str(via_from_str) == str(via_symbol_kw) == str(via_plain) == "BTCUSDT.BITGET" else 0
        ),
    }
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={},
        initial_capital=1000.0,
        trade_size="1",
    )

    assert metrics["execution_mode"] == "python_entrypoint"
    assert metrics["total_trades"] == 1
    assert metrics["final_equity"] == 1001.0


def test_execute_strategy_code_supports_bar_type_construction_variants() -> None:
    code = """
from nautilus_trader.model.data import BarType, BarSpecification
from nautilus_trader.model.enums import AggregationSource, BarAggregation, PriceType
from nautilus_trader.model.identifiers import InstrumentId

def run(context):
    instrument_id = InstrumentId.from_str("BTCUSDT.BITGET")
    via_from_str = BarType.from_str("BTCUSDT.BITGET-1-DAY-LAST-EXTERNAL")
    via_ctor = BarType(
        instrument_id,
        BarSpecification(1, BarAggregation.DAY, PriceType.LAST),
        AggregationSource.EXTERNAL,
    )
    return {
        "total_trades": 1,
        "final_equity": context["initial_capital"] + (
            1 if str(via_from_str) == str(via_ctor) == "BTCUSDT.BITGET-1-DAY-LAST-EXTERNAL" else 0
        ),
    }
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={},
        initial_capital=1000.0,
        trade_size="1",
    )

    assert metrics["execution_mode"] == "python_entrypoint"
    assert metrics["total_trades"] == 1
    assert metrics["final_equity"] == 1001.0


def test_fake_bar_numeric_fields_support_as_double() -> None:
    bar = BacktestRunner._FakeBar(close=1.5, high=2.5, low=1.0, volume=10.0)

    assert bar.close.as_double() == 1.5
    assert bar.high.as_double() == 2.5
    assert bar.low.as_double() == 1.0
    assert bar.volume.as_double() == 10.0


def test_strategy_replay_runtime_supports_make_qty_and_net_position_checks() -> None:
    runtime = BacktestRunner._StrategyReplayRuntime(
        initial_capital=1000.0,
        instrument_id="BTC/USDT",
    )
    strategy = type("DemoStrategy", (), {})()
    runtime.bind(strategy)

    instrument = strategy.cache.instrument("BTC/USDT")
    assert instrument.make_qty(0.123) == 0.123

    assert strategy.portfolio.is_net_long("BTC/USDT") is False
    assert strategy.portfolio.is_net_short("BTC/USDT") is False

    runtime.position_qty = 1.0
    assert strategy.portfolio.is_net_long("BTC/USDT") is True
    assert strategy.portfolio.is_net_short("BTC/USDT") is False

    runtime.position_qty = -1.0
    assert strategy.portfolio.is_net_long("BTC/USDT") is False
    assert strategy.portfolio.is_net_short("BTC/USDT") is True


def test_order_factory_market_accepts_missing_time_in_force() -> None:
    factory = BacktestRunner._StrategyReplayRuntime._OrderFactory()

    order = factory.market(
        instrument_id="BTC/USDT",
        order_side="BUY",
        quantity=1.23,
    )

    assert order["instrument_id"] == "BTC/USDT"
    assert order["order_side"] == "BUY"
    assert order["quantity"] == 1.23
    assert order["time_in_force"] == ""


def test_order_factory_supports_stop_market_orders() -> None:
    factory = BacktestRunner._StrategyReplayRuntime._OrderFactory()

    order = factory.stop_market(
        instrument_id="BTC/USDT",
        order_side="SELL",
        quantity=0.5,
        trigger_price=95000.0,
    )

    assert order["instrument_id"] == "BTC/USDT"
    assert order["order_side"] == "SELL"
    assert order["quantity"] == 0.5
    assert order["trigger_price"] == 95000.0
    assert order["time_in_force"] == ""
    assert order["order_type"] == "stop_market"


def test_execute_strategy_code_degrades_to_warning_on_import_failure() -> None:
    code = """
from nautilus_trader.core.missing import Nope
""".strip()
    df = pd.DataFrame(
        [
            {"timestamp": pd.Timestamp("2026-01-01"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ]
    )

    metrics = BacktestRunner()._execute_strategy_code(
        df=df,
        strategy_code=code,
        strategy_config={},
        initial_capital=1000.0,
        trade_size="1",
    )

    assert metrics["execution_mode"] == "strategy_code_fallback"
    assert metrics["total_trades"] == 0
    assert metrics["final_equity"] == 1000.0
    assert "NautilusTrader execution failed:" in metrics["execution_warning"]


def test_normalize_strategy_code_extracts_python_from_mixed_payload_fragment() -> None:
    raw = """
"perception": {
  "donchian_period": 20
},
"strategy_code": "from nautilus_trader.config import StrategyConfig\\n\\nclass DemoConfig(StrategyConfig):\\n    fast_period: int = 12\\n"
""".strip()

    normalized = BacktestRunner.normalize_strategy_code(raw)

    assert normalized.startswith("from nautilus_trader.config import StrategyConfig")
    assert "class DemoConfig(StrategyConfig):" in normalized
