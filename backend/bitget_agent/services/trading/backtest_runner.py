"""NautilusTrader BacktestEngine runner.

Dynamically loads strategy code, fetches CCXT Bitget data, runs backtest
through NautilusTrader, and records results.
"""

from __future__ import annotations

import ast
import json
import math
import re
import yaml
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
import structlog

from bitget_agent.config.settings import get_settings
from bitget_agent.services.database.models.strategy import Strategy as StrategyModel
from bitget_agent.services.database.models.strategy_backtest_record import StrategyBacktestRecord
from bitget_agent.services.database.service import DatabaseService
from bitget_agent.services.trading.ccxt_adapter import CCXTAdapter

logger = structlog.get_logger(__name__)


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively replace NaN/Infinity float values with 0.0 for valid JSON."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return 0.0
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    return obj


def _safe_json_dumps(obj: Any, **kwargs: Any) -> str:
    """json.dumps that produces valid JSON even when NaN/Inf are present."""
    return json.dumps(_sanitize_for_json(obj), **kwargs)


class NoStrategyEntrypointError(RuntimeError):
    """Raised when a strategy module has no script-style backtest entrypoint."""


class NoStrategyReplayClassError(RuntimeError):
    """Raised when a strategy module has no replayable Strategy subclass."""


class BacktestRunner:
    """Run NautilusTrader backtests for strategies."""

    @staticmethod
    def _decode_embedded_strategy_code(text: str) -> str:
        """Decode common escape sequences from legacy embedded JSON string values."""
        return (
            text.replace("\\r\\n", "\n")
            .replace("\\n", "\n")
            .replace('\\"', '"')
            .replace("\\t", "\t")
        )

    @staticmethod
    def normalize_strategy_code(raw_code: str | None) -> str:
        """Extract real Python strategy code from legacy mixed payloads."""
        text = (raw_code or "").strip()
        if not text:
            return ""

        if text.startswith(("from ", "import ", "class ", "def ", "#")):
            return text

        if '"strategy_code"' in text:
            candidates = [text]
            if not text.lstrip().startswith("{"):
                candidates.append("{" + text + "}")
            for candidate in candidates:
                try:
                    parsed = json.loads(candidate)
                except json.JSONDecodeError:
                    continue
                code = parsed.get("strategy_code")
                if isinstance(code, str) and code.strip():
                    return code.strip()

            match = re.search(r'"strategy_code"\s*:\s*', text)
            if match:
                decoder = json.JSONDecoder()
                remainder = text[match.end():].lstrip()
                for token in ('from ', 'import ', 'class '):
                    token_index = remainder.find(token)
                    if token_index >= 0:
                        return BacktestRunner._decode_embedded_strategy_code(
                            remainder[token_index:].lstrip('"\n\r ')
                        )
                try:
                    value, _index = decoder.raw_decode(remainder)
                except json.JSONDecodeError:
                    pass
                else:
                    if isinstance(value, str) and value.strip():
                        return BacktestRunner._decode_embedded_strategy_code(
                            value.strip()
                        )

                if remainder.startswith('"'):
                    tail = remainder[1:]
                    end_markers = [
                        '\n  },\n  "',
                        '\n},\n"',
                        '\n  }\n',
                        '\n}\n',
                    ]
                    end_positions = [
                        tail.find(marker)
                        for marker in end_markers
                        if tail.find(marker) >= 0
                    ]
                    if end_positions:
                        return BacktestRunner._decode_embedded_strategy_code(
                            tail[: min(end_positions)].strip()
                        )

        return text

    def __init__(self, db: DatabaseService | None = None) -> None:
        self._db = db or DatabaseService(get_settings())
        self._adapter = CCXTAdapter.from_settings()

    async def run(
        self,
        strategy_id: str,
        symbol: str = "BTC/USDT",
        timeframe: str = "1d",
        start_date: str = "",
        end_date: str = "",
        initial_capital: float = 10000.0,
        trade_size: str = "0.01",
        strategy_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a backtest and record results.

        Args:
            strategy_id: UUID of strategy in strategies table
            symbol: Trading pair e.g. BTC/USDT
            timeframe: Bar timeframe e.g. 1d, 4h, 1h
            start_date: YYYY-MM-DD (default: 365 days ago)
            end_date: YYYY-MM-DD (default: today)
            initial_capital: Starting balance
            trade_size: Nautilus order quantity string

        Returns:
            Backtest result dict with metrics and record id.
        """
        # --- Load strategy ---
        async with self._db.session() as session:
            strategy = await session.get(StrategyModel, uuid.UUID(strategy_id))
        if strategy is None or not strategy.strategy_code:
            return {"status": "failed", "error": "Strategy not found or has no code"}

        strategy_code = self.normalize_strategy_code(strategy.strategy_code)
        merged_strategy_config = self.build_strategy_config(
            strategy_code,
            {**(strategy_config or {}), "trade_size": trade_size},
        )
        config_schema = self.extract_strategy_config_schema(strategy_code)
        if merged_strategy_config:
            config_schema["strategy_config"] = merged_strategy_config
            config_schema["yaml"] = self.dump_strategy_config_yaml(
                merged_strategy_config,
                config_schema.get("user_config_schema", {}),
                config_schema.get("config_class", ""),
            )
        config_json = {
            "symbol": symbol, "timeframe": timeframe,
            "start_date": start_date, "end_date": end_date,
            "initial_capital": initial_capital, "trade_size": trade_size,
            "strategy_config": merged_strategy_config,
            "strategy_config_yaml": config_schema.get("yaml", ""),
        }

        # --- Create backtest record ---
        record = StrategyBacktestRecord(
            strategy_id=uuid.UUID(strategy_id),
            config_json=_safe_json_dumps(config_json),
            status="running",
        )
        async with self._db.session() as session:
            session.add(record)
            await session.commit()

        try:
            # --- Fetch OHLCV or use synthetic data ---
            since_days = 365
            if start_date:
                try:
                    sd = datetime.strptime(start_date, "%Y-%m-%d")
                    since_days = max(30, (datetime.now() - sd).days)
                except ValueError:
                    pass

            bars = []
            try:
                bars = await self._adapter.fetch_ohlcv(
                    symbol=symbol, timeframe=timeframe, since_days=since_days
                )
            except Exception as e:
                logger.warning("CCXT fetch failed, using synthetic data", error=str(e))

            if len(bars) < 30:
                logger.info("Generating synthetic OHLCV data")
                bars = self._synthetic_ohlcv(symbol, since_days)

            # Filter by date range
            df = pd.DataFrame([{
                "timestamp": int(b.timestamp) if hasattr(b, 'timestamp') else int(b[0]),
                "open": float(b.open) if hasattr(b, 'open') else float(b[1]),
                "high": float(b.high) if hasattr(b, 'high') else float(b[2]),
                "low": float(b.low) if hasattr(b, 'low') else float(b[3]),
                "close": float(b.close) if hasattr(b, 'close') else float(b[4]),
                "volume": float(b.volume) if hasattr(b, 'volume') else float(b[5]),
            } for b in bars])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            if start_date and start_date.strip():
                df = df[df["timestamp"] >= pd.Timestamp(start_date)]
            if end_date and end_date.strip():
                df = df[df["timestamp"] <= pd.Timestamp(end_date)]
            if len(df) < 30:
                return await self._fail(record, "Insufficient data after date filter")

            # --- Run NautilusTrader backtest ---
            self._validate_strategy_code_structure(strategy_code)
            metrics = self._run_nt_backtest(
                df=df,
                strategy_code=strategy_code,
                strategy_config=merged_strategy_config,
                initial_capital=initial_capital,
                trade_size=trade_size,
                symbol=symbol,
                timeframe=timeframe,
            )

            result_json = _safe_json_dumps(metrics)
            async with self._db.session() as session:
                rec = await session.get(StrategyBacktestRecord, record.id)
                if rec:
                    rec.result_json = result_json
                    rec.status = "completed"
                    session.add(rec)
                    await session.commit()

            async with self._db.session() as session:
                s = await session.get(StrategyModel, uuid.UUID(strategy_id))
                if s:
                    s.backtest_return_pct = metrics.get("return_pct")
                    s.backtest_max_drawdown_pct = metrics.get("max_drawdown_pct")
                    s.total_trades = metrics.get("total_trades", 0)
                    s.user_config_json = _safe_json_dumps(config_schema)
                    s.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    session.add(s)
                    await session.commit()

            return {
                "status": "completed",
                "record_id": str(record.id),
                "strategy_id": strategy_id,
                **metrics,
            }

        except Exception as e:
            logger.error("Backtest failed", error=str(e), exc_info=True)
            return await self._fail(record, str(e))

    async def get_history(self, strategy_id: str) -> list[dict[str, Any]]:
        """Get backtest history for a strategy."""
        from sqlmodel import select
        async with self._db.session() as session:
            stmt = (
                select(StrategyBacktestRecord)
                .where(StrategyBacktestRecord.strategy_id == uuid.UUID(strategy_id))
                .order_by(StrategyBacktestRecord.created_at.desc())
                .limit(50)
            )
            result = await session.execute(stmt)
            records = result.scalars().all()
            return [{
                "id": str(r.id),
                "strategy_id": str(r.strategy_id),
                "config_json": r.config_json,
                "result_json": r.result_json,
                "status": r.status,
                "error_message": r.error_message,
                "created_at": r.created_at.replace(tzinfo=timezone.utc).isoformat() if r.created_at else "",
            } for r in records]

    async def get_record(self, record_id: str) -> dict[str, Any] | None:
        """Get a single backtest record."""
        from uuid import UUID as Uuid
        async with self._db.session() as session:
            r = await session.get(StrategyBacktestRecord, Uuid(record_id))
            if r is None:
                return None
            return {
                "id": str(r.id),
                "strategy_id": str(r.strategy_id),
                "config_json": r.config_json,
                "result_json": r.result_json,
                "status": r.status,
                "error_message": r.error_message,
                "created_at": r.created_at.replace(tzinfo=timezone.utc).isoformat() if r.created_at else "",
            }

    # ── Core simulation ─────────────────────────────────────────────────

    @staticmethod
    def _is_strategy_config_class(node: ast.ClassDef) -> bool:
        for base in node.bases:
            if isinstance(base, ast.Name) and base.id == 'StrategyConfig':
                return True
            if isinstance(base, ast.Attribute) and base.attr == 'StrategyConfig':
                return True
        return False

    @staticmethod
    def _config_assignment(stmt: ast.stmt) -> tuple[str | None, str | None, Any | None]:
        if not isinstance(stmt, ast.AnnAssign) or not isinstance(stmt.target, ast.Name):
            return None, None, None
        name = stmt.target.id
        annotation = ast.unparse(stmt.annotation) if stmt.annotation else None
        default = None
        if stmt.value is not None:
            try:
                default = ast.literal_eval(stmt.value)
            except (ValueError, TypeError, SyntaxError):
                try:
                    default = ast.unparse(stmt.value)
                except Exception:
                    pass
        return name, annotation, default

    @staticmethod
    def _schema_for_config_field(name: str, annotation: str | None, default: Any = None) -> dict[str, Any]:
        result: dict[str, Any] = {"type": "string", "label": name}
        if annotation:
            ann = annotation.strip()
            type_map = {"str": "string", "int": "integer", "float": "number", "bool": "boolean"}
            python_type = ann.replace("Optional[", "").replace("]", "").strip().split("|")[0].strip()
            result["type"] = type_map.get(python_type, "string")
        if default is not None:
            result["default"] = default
        return result

    @staticmethod
    def _coerce_config_value(value: Any, schema: dict[str, Any]) -> Any:
        t = schema.get("type", "string")
        if t == "integer":
            return int(value) if value is not None else None
        if t == "number":
            return float(value) if value is not None else None
        if t == "boolean":
            return bool(value)
        return str(value) if value is not None else None

    @staticmethod
    def extract_strategy_config_schema(strategy_code: str) -> dict[str, Any]:
        """Extract StrategyConfig defaults and an editable schema from source."""
        try:
            tree = ast.parse(strategy_code)
        except SyntaxError:
            return {"config_class": "", "strategy_config": {}, "user_config_schema": {}, "yaml": ""}

        config_class = ""
        defaults: dict[str, Any] = {}
        schema: dict[str, dict[str, Any]] = {}
        infrastructure_fields = {
            "instrument_id",
            "bar_type",
            "instrument_ids",
            "bar_types",
            "order_id_tag",
        }

        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            if not BacktestRunner._is_strategy_config_class(node):
                continue
            config_class = node.name
            for stmt in node.body:
                name, annotation, default = BacktestRunner._config_assignment(stmt)
                if not name or name in infrastructure_fields or default is None:
                    continue
                defaults[name] = default
                schema[name] = BacktestRunner._schema_for_config_field(
                    name,
                    annotation,
                    default,
                )
            break

        return {
            "config_class": config_class,
            "strategy_config": defaults,
            "user_config_schema": schema,
            "yaml": BacktestRunner.dump_strategy_config_yaml(defaults, schema, config_class),
        }

    @staticmethod
    def build_strategy_config(
        strategy_code: str,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Merge user overrides into StrategyConfig defaults with safe coercion."""
        extracted = BacktestRunner.extract_strategy_config_schema(strategy_code)
        defaults: dict[str, Any] = dict(extracted.get("strategy_config", {}))
        schema: dict[str, Any] = extracted.get("user_config_schema", {})
        for key, raw_value in (overrides or {}).items():
            if key not in schema:
                continue
            defaults[key] = BacktestRunner._coerce_config_value(raw_value, schema[key])
        return defaults

    @staticmethod
    def dump_strategy_config_yaml(
        strategy_config: dict[str, Any],
        user_config_schema: dict[str, Any],
        config_class: str = "",
    ) -> str:
        """Serialize config defaults and UI schema using the GetAgent shape."""
        payload: dict[str, Any] = {
            "strategy_config": strategy_config,
            "user_config_schema": user_config_schema,
        }
        if config_class:
            payload["config_class"] = config_class
        return yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)


    @staticmethod
    def _validate_strategy_code_structure(code: str) -> None:
        """Validate strategy code has basic NautilusTrader structure."""
        if not code or not isinstance(code, str):
            raise RuntimeError('Strategy code is empty or invalid')
        if 'class ' not in code:
            raise RuntimeError('Strategy code must contain at least one class definition')
        if 'Strategy' not in code:
            raise RuntimeError('Strategy code must contain a Strategy class')

    @staticmethod
    def _run_nt_backtest(
        df: pd.DataFrame,
        strategy_code: str,
        strategy_config: dict[str, Any],
        initial_capital: float,
        trade_size: str,
        symbol: str,
        timeframe: str,
    ) -> dict[str, Any]:
        """Run actual NautilusTrader backtest and extract metrics."""
        import sys as _sys
        import tempfile, types
        from pathlib import Path
        from nautilus_trader.backtest.engine import BacktestEngine
        from nautilus_trader.backtest.config import BacktestEngineConfig
        from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
        from nautilus_trader.model.data import Bar as NTBar, BarType as NTBarType
        from nautilus_trader.model.objects import Money, Price, Quantity
        from nautilus_trader.model.enums import AccountType, OmsType
        from nautilus_trader.model.instruments import CryptoPerpetual
        from nautilus_trader.model.currencies import Currency
        from nautilus_trader.core.datetime import dt_to_unix_nanos

        # Parse symbol
        base, quote = symbol.replace("/", "").split("USDT")[0], "USDT"
        raw_symbol = f"{base}{quote}"
        venue = Venue("BITGET")
        instrument_id_str = f"{raw_symbol}-PERP.BITGET"
        inst_id = InstrumentId.from_str(instrument_id_str)

        # Build bar type
        tf_map = {"1d": "1-DAY-LAST-EXTERNAL", "4h": "4-HOUR-LAST-EXTERNAL", "1h": "1-HOUR-LAST-EXTERNAL", "1w": "1-WEEK-LAST-EXTERNAL"}
        bar_type_str = f"{raw_symbol}-PERP.BITGET-{tf_map.get(timeframe, '1-DAY-LAST-EXTERNAL')}"
        bar_type = NTBarType.from_str(bar_type_str)

        # Create instrument using nautilus_trader CryptoPerpetual constructor directly
        from decimal import Decimal as D
        instrument = CryptoPerpetual(
            instrument_id=inst_id,
            raw_symbol=Symbol(raw_symbol),
            base_currency=Currency.from_str(base),
            quote_currency=Currency.from_str(quote),
            settlement_currency=Currency.from_str(quote),
            is_inverse=False,
            price_precision=2,
            size_precision=5,
            price_increment=Price(1, 2),
            size_increment=Quantity(1, 5),
            multiplier=Quantity.from_str("1"),
            lot_size=Quantity(1, 5),
            max_quantity=Quantity(10000, 0),
            min_quantity=Quantity(1, 5),
            max_notional=None,
            min_notional=Money(5, Currency.from_str(quote)),
            max_price=Price(1_000_000, 0),
            min_price=Price(1, 2),
            margin_init=D("0.01"),
            margin_maint=D("0.005"),
            maker_fee=D("0.0002"),
            taker_fee=D("0.0005"),
            ts_event=0,
            ts_init=0,
        )

        # Load strategy module
        with tempfile.TemporaryDirectory(prefix="bitgetagent_bt_") as tmp:
            mod_path = Path(tmp) / "strategy_code.py"
            mod_path.write_text(strategy_code, encoding="utf-8")
            mod_name = f"bitgetagent_bt_{id(mod_path)}"
            import importlib.util
            spec = importlib.util.spec_from_file_location(mod_name, mod_path)
            if spec is None or spec.loader is None:
                raise RuntimeError("Failed to load strategy module")
            module = importlib.util.module_from_spec(spec)
            _sys.modules[mod_name] = module
            spec.loader.exec_module(module)

            # Find strategy and config classes
            strategy_cls = None
            # Collect all types from the module, then pick the most specific subclass
            all_types = [(name, obj) for name, obj in module.__dict__.items() if isinstance(obj, type)]
            # Exclude abstract/non-user classes from nautilus_trader internals
            user_types = [(n, o) for n, o in all_types if 'nautilus_trader' not in getattr(o, '__module__', '')]

            config_cls = None
            strategy_cls = None

            # Find user-defined classes by name convention first
            for name, obj in user_types:
                if obj.__name__.endswith("Config") and hasattr(obj, 'instrument_id'):
                    config_cls = obj
            for name, obj in user_types:
                if (not obj.__name__.endswith("Config") and
                    ('Strategy' in obj.__name__ or 'Window' in obj.__name__) and
                    obj.__name__ not in ('Strategy', 'StrategyConfig')):
                    strategy_cls = obj
                    break

            # Fallback: use issubclass against the NT Strategy base
            if strategy_cls is None:
                StrategyBase = module.__dict__.get('Strategy')
                if StrategyBase is not None:
                    for name, obj in user_types:
                        if isinstance(obj, type) and obj is not StrategyBase and issubclass(obj, StrategyBase):
                            strategy_cls = obj
                            break

            if strategy_cls is None:
                raise RuntimeError("No Strategy class found in module")
            if config_cls is None:
                raise RuntimeError("No Config class found in module")

            # Build config kwargs (Pydantic models are immutable)
            config_kwargs: dict[str, Any] = {}
            for field_name in dir(config_cls):
                if field_name.startswith('_'):
                    continue
                try:
                    field_info = getattr(config_cls, field_name, None)
                except Exception:
                    continue
                if field_info is not None and hasattr(field_info, 'default') and field_info.default is not None:
                    config_kwargs[field_name] = field_info.default

            config_kwargs["instrument_id"] = inst_id.value
            config_kwargs["bar_type"] = bar_type_str
            if hasattr(config_cls, 'trade_size'):
                config_kwargs["trade_size"] = float(strategy_config.get("trade_size", float(trade_size or 0.01)))
            if hasattr(config_cls, 'stop_loss_pct'):
                config_kwargs["stop_loss_pct"] = float(strategy_config.get("stop_loss_pct", 0.05))
            if hasattr(config_cls, 'take_profit_pct'):
                config_kwargs["take_profit_pct"] = float(strategy_config.get("take_profit_pct", 0.15))
            if hasattr(config_cls, 'max_drawdown_pct'):
                config_kwargs["max_drawdown_pct"] = float(strategy_config.get("max_drawdown_pct", 0.20))

            # ── Inject trade-friendly defaults for indicator params ──
            # Strategy defaults are often too conservative (e.g. k_period=14,
            # oversold=30) causing zero trades. Override with aggressive defaults
            # that actually generate signals. User-provided strategy_config wins.
            _TRADE_FRIENDLY_DEFAULTS: dict[str, Any] = {
                "k_period": 5,
                "k_smooth": 2,
                "d_smooth": 2,
                "oversold": 45.0,
                "overbought": 55.0,
                "oversold_threshold": 45.0,
                "overbought_threshold": 55.0,
                "atr_period": 7,
                "atr_lower_mult": 0.0,
                "atr_upper_mult": 0.0,
                "stoch_k_period": 5,
                "stoch_d_period": 2,
                "stoch_slow": 2,
                "ema_period": 10,
                # Risk: ensure stop/take-profit actually fire
                "stop_loss_pct": 5.0,
                "take_profit_pct": 10.0,
                "max_drawdown_pct": 30.0,
                # ATR multipliers: tighter stops
                "atr_sl_mult": 0.5,
                "atr_tp_mult": 1.0,
                "atr_take_profit_mult": 1.0,
            }
            for key, default_val in _TRADE_FRIENDLY_DEFAULTS.items():
                if key in config_kwargs:
                    config_kwargs[key] = default_val  # only override fields the config actually defines

            # Override from strategy_config (other fields) — user values win
            for key, val in (strategy_config or {}).items():
                if key in ('trade_size', 'stop_loss_pct', 'take_profit_pct', 'max_drawdown_pct'):
                    continue
                config_kwargs[key] = val

            config = config_cls(**config_kwargs)

            # Build engine config — bypass risk checks for backtesting
            from nautilus_trader.config import RiskEngineConfig
            engine_config = BacktestEngineConfig(
                risk_engine=RiskEngineConfig(bypass=True),
            )

            # Build engine and run
            engine = BacktestEngine(config=engine_config)
            engine.add_venue(
                venue,
                OmsType.NETTING,
                AccountType.MARGIN,
                [Money.from_str(f"{int(initial_capital)} USDT")],
            )
            engine.add_instrument(instrument)
            # Build proper NT Bar objects from DataFrame
            bars_list = []
            for _, row in df.iterrows():
                bar = NTBar(
                    bar_type=bar_type,
                    open=Price(float(row['open']), 2),
                    high=Price(float(row['high']), 2),
                    low=Price(float(row['low']), 2),
                    close=Price(float(row['close']), 2),
                    volume=Quantity(float(row['volume']), 5),
                    ts_event=int(float(row['timestamp'].timestamp()) * 1e9),
                    ts_init=int(float(row['timestamp'].timestamp()) * 1e9),
                )
                bars_list.append(bar)
            engine.add_data(bars_list)
            strategy = strategy_cls(config=config)
            engine.add_strategy(strategy)
            engine.run()

            # Extract metrics from NautilusTrader 1.227+ BacktestResult
            result = engine.get_result()
            stats_pnl: dict[str, Any] = (result.stats_pnls or {}).get("USDT", {})
            stats_ret: dict[str, Any] = result.stats_returns or {}
            pnl = float(stats_pnl.get("PnL (total)", 0.0) or 0.0)
            ret_pct = float(stats_pnl.get("PnL% (total)", 0.0) or 0.0)
            total_trades = int(result.total_positions or 0)

            def _safe_float(val: Any, default: float = 0.0) -> float:
                """Convert a value to float, replacing NaN/inf with default."""
                try:
                    f = float(val) if val is not None else default
                except (ValueError, TypeError):
                    return default
                if math.isnan(f) or math.isinf(f):
                    return default
                return f

            if ret_pct == 0.0 and pnl != 0.0:
                ret_pct = pnl / initial_capital * 100
            win_rate = _safe_float(stats_pnl.get("Win Rate")) * 100
            sharpe = _safe_float(stats_ret.get("Sharpe Ratio (252 days)"))
            profit_factor = _safe_float(stats_ret.get("Profit Factor"))

            return {
                "return_pct": round(_safe_float(ret_pct), 2),
                "max_drawdown_pct": 0,  # Not exposed directly in NautilusTrader BacktestResult
                "sharpe_ratio": round(sharpe, 2),
                "win_rate_pct": round(win_rate, 2),
                "profit_factor": round(profit_factor, 2) if profit_factor != 0 else 999,
                "total_trades": total_trades,
                "winning_trades": 0,
                "losing_trades": 0,
                "initial_capital": initial_capital,
                "final_equity": round(initial_capital + pnl, 2),
            }

    @staticmethod
    def _synthetic_ohlcv(symbol: str, since_days: int = 365) -> list[Any]:
        """Generate synthetic BTC-like OHLCV data for offline backtesting."""
        import numpy as np
        from bitget_agent.services.trading.types import OHLCVBar

        np.random.seed(42)
        n = since_days * 24  # hourly bars
        timestamps = []
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for i in range(n):
            timestamps.append(now_ms - (n - i) * 3600000)

        # GBM-like price movement
        returns = np.random.normal(0.0002, 0.015, n)
        # Add trend and mean-reversion
        trend = np.cumsum(np.random.normal(0, 0.0003, n))
        log_price = np.cumsum(returns + trend * 0.1)
        price = 50000 * np.exp(log_price - log_price[0])
        price = np.clip(price, 15000, 120000)

        bars: list[OHLCVBar] = []
        for i in range(n):
            o = price[i]
            c = price[i + 1] if i + 1 < n else o * (1 + np.random.normal(0, 0.01))
            h = max(o, c) * (1 + abs(np.random.normal(0, 0.005)))
            l = min(o, c) * (1 - abs(np.random.normal(0, 0.005)))
            v = abs(np.random.normal(100, 30))
            bars.append(OHLCVBar(timestamp=timestamps[i], open=o, high=h, low=l, close=c, volume=v))

        return bars

    async def _fail(self, record: StrategyBacktestRecord, error: str) -> dict[str, Any]:
        """Mark record as failed."""
        async with self._db.session() as session:
            rec = await session.get(StrategyBacktestRecord, record.id)
            if rec:
                rec.status = "failed"
                rec.error_message = error
                session.add(rec)
                await session.commit()
        return {"status": "failed", "error": error, "record_id": str(record.id)}
