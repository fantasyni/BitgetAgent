"""GenerateStrategyTool — Natural language → trading strategy code (LLM-powered)."""

from __future__ import annotations

import asyncio
import warnings
from contextlib import suppress
from typing import Callable
from typing import Any
from uuid import UUID

from bitget_agent.services.trading.backtest_runner import BacktestRunner
from bitget_agent.services.trading.strategy_code_validator import StrategyCodeValidator
from bitget_agent.services.trading.strategy_generator import StrategyGenerator
from bitget_agent.tools.base import BaseTool, ToolCategory, ToolContext, ToolResult


def build_strategy_chat_backtest_loop_service() -> Any:
    """Lazy import the autofix loop service builder for easier testing."""
    from bitget_agent.services.trading.strategy_chat_backtest_loop_service import (
        build_strategy_chat_backtest_loop_service as _build_service,
    )

    return _build_service()


class GenerateStrategyTool(BaseTool):
    """Generate a trading strategy from natural language via LLM."""

    name: str = "generate_trading_strategy"
    description: str = (
        "CREATE A TRADING STRATEGY from natural language using DeepSeek LLM. "
        "This is the PRIMARY tool for strategy creation in BitgetAgent. "
        "Use this whenever the user describes a trading strategy idea, "
        "mentions creating/designing/building a strategy or Playbook, "
        "or asks to generate strategy code. "
        "Analyzes 4 dimensions and returns saved strategy_id for backtesting."
    )
    category: ToolCategory = ToolCategory.TRADING
    version: str = "1.2.0"
    timeout_sec: int = 3000
    max_generation_attempts: int = 3

    @staticmethod
    def _backtest_has_trades(backtest_result: dict[str, Any] | None) -> bool:
        if not isinstance(backtest_result, dict):
            return False
        status = str(backtest_result.get("status") or "").strip().lower()
        try:
            total_trades = int(backtest_result.get("total_trades") or 0)
        except (TypeError, ValueError):
            total_trades = 0
        return status == "completed" and total_trades >= 1

    @staticmethod
    def _build_backtest_summary(backtest_result: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(backtest_result, dict):
            return None
        return {
            "status": backtest_result.get("status"),
            "record_id": backtest_result.get("record_id"),
            "total_trades": backtest_result.get("total_trades", 0),
            "return_pct": backtest_result.get("return_pct"),
            "max_drawdown_pct": backtest_result.get("max_drawdown_pct"),
            "win_rate_pct": backtest_result.get("win_rate_pct"),
            "profit_factor": backtest_result.get("profit_factor"),
            "error": backtest_result.get("error"),
        }

    @staticmethod
    def _can_try_autofix(context: ToolContext) -> bool:
        try:
            UUID(str(context.session_id))
            UUID(str(context.user_id))
        except (TypeError, ValueError):
            return False
        return True

    @staticmethod
    def _build_autofix_summary(loop_result: Any) -> dict[str, Any]:
        return {
            "success": bool(getattr(loop_result, "success", False)),
            "completed_reason": getattr(loop_result, "completed_reason", None),
            "final_total_trades": getattr(loop_result, "final_total_trades", 0),
            "final_strategy_id": (
                str(getattr(loop_result, "final_strategy_id", "") or "") or None
            ),
            "final_proposal_id": (
                str(getattr(loop_result, "final_proposal_id", "") or "") or None
            ),
        }

    @staticmethod
    def _progress_callback(context: ToolContext) -> Callable[[dict[str, Any]], None] | None:
        callback = context.extra.get("on_progress")
        return callback if callable(callback) else None

    @classmethod
    def _emit_progress(
        cls,
        context: ToolContext,
        *,
        task_suffix: str,
        label: str,
        status: str,
        order: int,
        progress: float | None = None,
    ) -> None:
        callback = cls._progress_callback(context)
        if callback is None:
            return
        payload: dict[str, Any] = {
            "task_id": f"generate_strategy:{task_suffix}",
            "label": label,
            "status": status,
            "order": order,
        }
        if progress is not None:
            payload["progress"] = progress
        callback(payload)

    @classmethod
    async def _await_with_heartbeat(
        cls,
        context: ToolContext,
        awaitable: Any,
        *,
        task_suffix: str,
        label: str,
        order: int,
        heartbeat_sec: float = 20.0,
    ) -> Any:
        callback = cls._progress_callback(context)
        if callback is None:
            return await awaitable

        done = asyncio.Event()

        async def heartbeat() -> None:
            while not done.is_set():
                await asyncio.sleep(heartbeat_sec)
                if done.is_set():
                    break
                cls._emit_progress(
                    context,
                    task_suffix=task_suffix,
                    label=label,
                    status="in_progress",
                    order=order,
                )

        heartbeat_task = asyncio.create_task(heartbeat())
        try:
            return await awaitable
        finally:
            done.set()
            heartbeat_task.cancel()
            with suppress(asyncio.CancelledError):
                await heartbeat_task

    @staticmethod
    def _with_strategy_code(spec: Any, strategy_code: str) -> Any:
        if getattr(spec, "strategy_code", None) == strategy_code:
            return spec
        with suppress(Exception):
            spec.strategy_code = strategy_code
            return spec
        model_copy = getattr(spec, "model_copy", None)
        if callable(model_copy):
            with suppress(Exception):
                return model_copy(update={"strategy_code": strategy_code})
        data = getattr(spec, "__dict__", None)
        if isinstance(data, dict):
            from types import SimpleNamespace

            cloned = dict(data)
            cloned["strategy_code"] = strategy_code
            return SimpleNamespace(**cloned)
        return spec

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": "Strategy description in natural language.",
                },
                "strategy_id": {
                    "type": "string",
                    "description": "If provided, UPDATE existing strategy instead of creating new. Use saved_id from previous generation or strategy ID from the list.",
                },
            },
            "required": ["description"],
        }

    async def execute(self, params: dict[str, Any], context: ToolContext) -> Any:
        warnings.warn(
            "GenerateStrategyTool is deprecated. Strategy code is now generated "
            "directly in strategy chat via the Chat-First paradigm. "
            "This tool will be removed in a future release.",
            DeprecationWarning,
            stacklevel=2,
        )
        description = params.get("description", "").strip()

        # Opening flow
        if not description or description.upper() == "OPENING":
            return ToolResult.ok(data={
                "status": "opening",
                "message": "How would you like to start?",
                "options": [
                    {"id": "A", "label": "Run Demo (BTC EMA trend)", "action": "generate_demo"},
                    {"id": "B", "label": "Give direction, help build skeleton", "action": "skeleton"},
                    {"id": "C", "label": "Describe full strategy", "action": "generate"},
                    {"id": "D", "label": "I have strategy code to review", "action": "review"},
                ],
            })

        # Demo
        if description == "__DEMO__":
            return ToolResult.ok(data={
                "status": "complete",
                "strategy_name": "btc_ema_cross_demo",
                "message": "Demo strategy ready: BTC/USDT daily, MA5/20 crossover, 5% stop loss.",
            })

        # LLM generation (runs in server's native async context — no event loop issue)
        try:
            gen = StrategyGenerator()
            validator = StrategyCodeValidator()
            spec = None
            validation_errors: list[str] = []
            self._emit_progress(
                context,
                task_suffix="generate",
                label="Generating strategy code",
                status="in_progress",
                order=0,
            )
            for _attempt_index in range(self.max_generation_attempts):
                candidate = await self._await_with_heartbeat(
                    context,
                    gen.generate_llm(description),
                    task_suffix="generate",
                    label="Generating strategy code",
                    order=0,
                )
                if not candidate.dimensions.is_complete:
                    spec = candidate
                    break
                normalized_code = validator.normalize(candidate.strategy_code)
                candidate = self._with_strategy_code(candidate, normalized_code)
                self._emit_progress(
                    context,
                    task_suffix="validate_code",
                    label="Validating generated code",
                    status="in_progress",
                    order=1,
                )
                validation = validator.validate(normalized_code)
                if validation.valid:
                    spec = candidate
                    validation_errors = []
                    break
                validation_errors = validation.errors
            if spec is None:
                self._emit_progress(
                    context,
                    task_suffix="validate_code",
                    label="Generated code was incomplete",
                    status="error",
                    order=1,
                )
                return ToolResult.ok(data={
                    "status": "code_invalid",
                    "message": "Strategy generation failed to produce valid complete code.",
                    "validation_error": validation_errors,
                })

            result: dict[str, Any] = {
                "status": "complete" if spec.dimensions.is_complete else "incomplete",
                "strategy_name": spec.name,
                "symbol": spec.symbol,
                "timeframe": spec.timeframe,
                "dimensions": {
                    "perception": spec.dimensions.perception,
                    "decision": spec.dimensions.decision,
                    "execution": spec.dimensions.execution,
                    "risk": spec.dimensions.risk,
                },
                "missing_dimensions": [d.value for d in spec.dimensions.missing_dimensions],
            }

            if not spec.dimensions.is_complete:
                missing_names = {"perception": "感知(Perception)", "decision": "决策(Decision)", "execution": "执行(Execution)", "risk": "风控(Risk)"}
                result["questions"] = spec.dimensions.missing_questions()
                result["NEED_USER_INPUT"] = True
                result["missing_summary"] = [f"{missing_names.get(d.value, d.value)}: {q}" for d, q in zip(spec.dimensions.missing_dimensions, spec.dimensions.missing_questions())]
                result["message"] = (
                    "策略信息不完整，请向用户确认以下维度：\n\n" +
                    "\n".join(f"  • {s}" for s in result["missing_summary"]) +
                    "\n\n用户回复后，将原始描述和用户回复合并为完整描述，再次调用本工具。"
                )
                result["original_description"] = description  # KEEP THIS — merge with user answers
            else:
                # Auto-save or update existing
                try:
                    from bitget_agent.services.trading.strategy_service import StrategyService
                    svc = StrategyService()
                    self._emit_progress(
                        context,
                        task_suffix="save",
                        label="Saving strategy",
                        status="in_progress",
                        order=2,
                    )
                    existing_id = params.get("strategy_id")
                    if existing_id:
                        updated = await svc.update(UUID(existing_id), strategy_code=spec.strategy_code)
                        if updated:
                            result["saved_id"] = existing_id
                            result["strategy_id"] = existing_id
                        else:
                            saved = await svc.create_from_spec(description=description, spec=spec)
                            result["saved_id"] = str(saved.id)
                            result["strategy_id"] = str(saved.id)
                    else:
                        saved = await svc.create_from_spec(description=description, spec=spec)
                        result["saved_id"] = str(saved.id)
                        result["strategy_id"] = str(saved.id)

                    try:
                        if context.session_id:
                            bind_chat_session = getattr(svc, "bind_chat_session", None)
                            if callable(bind_chat_session):
                                await bind_chat_session(
                                    UUID(str(result["strategy_id"])),
                                    UUID(str(context.session_id)),
                                )
                    except (TypeError, ValueError):
                        pass

                    self._emit_progress(
                        context,
                        task_suffix="backtest",
                        label="Running validation backtest",
                        status="in_progress",
                        order=3,
                    )
                    backtest_result = await self._await_with_heartbeat(
                        context,
                        BacktestRunner().run(
                            strategy_id=result["strategy_id"],
                            symbol=spec.symbol,
                            timeframe=spec.timeframe,
                            initial_capital=float(getattr(spec, "initial_capital", 10000.0)),
                            trade_size="0.01",
                        ),
                        task_suffix="backtest",
                        label="Running validation backtest",
                        order=3,
                    )
                    result["backtest"] = self._build_backtest_summary(backtest_result)
                    if self._backtest_has_trades(backtest_result):
                        result["status"] = "validated"
                        result["message"] = (
                            f"Strategy validated with {result['backtest']['total_trades']} trades. "
                            f"Strategy ID: {result['strategy_id']}"
                        )
                        self._emit_progress(
                            context,
                            task_suffix="validated",
                            label="Strategy validated",
                            status="completed",
                            order=4,
                        )
                    elif str(backtest_result.get("status") or "").strip().lower() == "completed":
                        result["status"] = "backtested_no_trades"
                        result["message"] = (
                            "Strategy generated and backtest completed, but no trades were produced. "
                            f"Strategy ID: {result['strategy_id']}"
                        )
                    else:
                        result["status"] = "backtest_failed"
                        result["message"] = (
                            "Strategy generated and saved, but the validation backtest failed. "
                            f"Strategy ID: {result['strategy_id']}"
                        )

                    if result["status"] in {"backtest_failed", "backtested_no_trades"} and self._can_try_autofix(context):
                        self._emit_progress(
                            context,
                            task_suffix="autofix",
                            label="Automatically fixing strategy and retrying backtest",
                            status="in_progress",
                            order=4,
                        )
                        loop_service = build_strategy_chat_backtest_loop_service()
                        loop_result = await self._await_with_heartbeat(
                            context,
                            loop_service.run_strategy_autofix_until_trades(
                                chat_session_id=UUID(str(context.session_id)),
                                user_id=UUID(str(context.user_id)),
                                user_request=description,
                                initial_backtest_result=backtest_result,
                            ),
                            task_suffix="autofix",
                            label="Automatically fixing strategy and retrying backtest",
                            order=4,
                        )
                        result["autofix"] = self._build_autofix_summary(loop_result)
                        if result["autofix"]["success"]:
                            result["status"] = "autofixed_validated"
                            result["message"] = (
                                "Strategy required automatic fixes before validation backtest produced trades. "
                                f"Strategy ID: {result['strategy_id']}"
                            )
                            self._emit_progress(
                                context,
                                task_suffix="validated",
                                label="Strategy validated after automatic fixes",
                                status="completed",
                                order=5,
                            )
                except Exception as e:
                    result["saved_id"] = None
                    result["save_error"] = str(e)
                    result["message"] = f"Strategy generated but save failed: {e}"
                    self._emit_progress(
                        context,
                        task_suffix="save",
                        label="Saving strategy failed",
                        status="error",
                        order=2,
                    )

            return ToolResult.ok(data=result)

        except Exception as e:
            self._emit_progress(
                context,
                task_suffix="generate",
                label="Strategy generation failed",
                status="error",
                order=0,
            )
            return ToolResult.ok(data={
                "status": "generation_failed",
                "message": f"Generation failed: {e}",
            })
