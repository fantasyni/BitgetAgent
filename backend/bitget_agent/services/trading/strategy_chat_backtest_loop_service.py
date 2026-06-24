"""Strategy chat auto-backtest loop service.

Orchestrates: backtest → evaluate → fix proposal → apply → repeat
until the backtest has >= 1 trade or max iterations are exhausted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Awaitable, Callable
from uuid import UUID

import structlog

from bitget_agent.services.trading.strategy_chat_service import StrategyChatService

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class StrategyAutofixIteration:
    """One round of the autofix loop."""

    round_index: int
    backtest_status: str
    total_trades: int
    record_id: str | None = None
    error: str | None = None
    execution_mode: str | None = None
    execution_warning: str | None = None
    proposal_id: UUID | None = None
    proposal_title: str | None = None
    proposal_summary: str | None = None
    llm_dialogue: str | None = None


@dataclass(frozen=True)
class StrategyAutofixLoopResult:
    """Result of running the autofix loop."""

    success: bool
    completed_reason: str
    iterations: list[StrategyAutofixIteration] = field(default_factory=list)
    final_total_trades: int = 0
    final_strategy_id: UUID | None = None
    final_proposal_id: UUID | None = None


class StrategyChatBacktestLoopService:
    """Runs backtest→fix loops for strategy-bound chat sessions."""

    def __init__(
        self,
        *,
        strategy_chat_service: StrategyChatService,
        run_backtest_once: Callable[..., Awaitable[dict[str, Any]]],
        generate_fix_proposal: Callable[..., Awaitable[dict[str, str] | None]] | None = None,
        generate_fast_fix_proposal: Callable[..., Awaitable[dict[str, str] | None]] | None = None,
        max_fix_iterations: int = 100,
    ) -> None:
        self._strategy_chat_service = strategy_chat_service
        self._run_backtest_once = run_backtest_once
        self._generate_fast_fix_proposal = generate_fast_fix_proposal
        self._generate_fix_proposal = generate_fix_proposal
        self._max_fix_iterations = max_fix_iterations

    # ── Result evaluation ─────────────────────────────────────────────────

    @staticmethod
    def _extract_total_trades(backtest_result: dict[str, Any]) -> int:
        metrics = backtest_result.get("metrics")
        if isinstance(metrics, dict):
            value = metrics.get("total_trades", 0)
        else:
            value = backtest_result.get("total_trades", 0)
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @classmethod
    def _backtest_has_trades(cls, backtest_result: dict[str, Any]) -> bool:
        status = str(backtest_result.get("status") or "").lower()
        return status == "completed" and cls._extract_total_trades(backtest_result) >= 1

    @staticmethod
    def _backtest_error_text(backtest_result: dict[str, Any]) -> str | None:
        error = backtest_result.get("error")
        if error is None:
            return None
        text = str(error).strip()
        return text or None

    @staticmethod
    def _backtest_execution_mode(backtest_result: dict[str, Any]) -> str | None:
        metrics = backtest_result.get("metrics")
        raw = (
            metrics.get("execution_mode")
            if isinstance(metrics, dict)
            else backtest_result.get("execution_mode")
        )
        text = str(raw or "").strip()
        return text or None

    @staticmethod
    def _backtest_execution_warning(backtest_result: dict[str, Any]) -> str | None:
        metrics = backtest_result.get("metrics")
        raw = (
            metrics.get("execution_warning")
            if isinstance(metrics, dict)
            else backtest_result.get("execution_warning")
        )
        text = str(raw or "").strip()
        return text or None

    # ── Main loop ─────────────────────────────────────────────────────────

    async def run_strategy_autofix_until_trades(
        self,
        *,
        chat_session_id: UUID,
        user_id: UUID,
        user_request: str,
        initial_backtest_result: dict[str, Any] | None = None,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> StrategyAutofixLoopResult:
        """Run backtest → fix loop until trades appear or limit reached.

        Args:
            on_progress: Optional async callback for streaming progress updates.
        """
        strategy = await self._strategy_chat_service._get_accessible_strategy_for_chat_session(
            chat_session_id, user_id
        )
        if strategy is None:
            return StrategyAutofixLoopResult(
                success=False, completed_reason="strategy_not_found"
            )

        iterations: list[StrategyAutofixIteration] = []
        latest_proposal_id: UUID | None = None

        async def _progress(msg: str) -> None:
            if on_progress:
                await on_progress(msg)

        for round_index in range(1, self._max_fix_iterations + 2):
            await _progress(f"Autofix round {round_index}: running backtest...")
            current_strategy = (
                await self._strategy_chat_service._get_accessible_strategy_for_chat_session(
                    chat_session_id,
                    user_id,
                )
            )
            if current_strategy is None:
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="strategy_not_found",
                    iterations=iterations,
                    final_strategy_id=strategy.id,
                    final_proposal_id=latest_proposal_id,
                )
            current_code = current_strategy.strategy_code or ""
            if round_index == 1 and initial_backtest_result is not None:
                backtest_result = initial_backtest_result
            else:
                backtest_result = await self._run_backtest_once(strategy=current_strategy)
            total_trades = self._extract_total_trades(backtest_result)
            error_text = self._backtest_error_text(backtest_result)
            execution_mode = self._backtest_execution_mode(backtest_result)
            execution_warning = self._backtest_execution_warning(backtest_result)

            # Success: we have trades
            if self._backtest_has_trades(backtest_result):
                iterations.append(
                    StrategyAutofixIteration(
                        round_index=round_index,
                        backtest_status=str(backtest_result.get("status") or ""),
                        total_trades=total_trades,
                        record_id=str(backtest_result.get("record_id") or "") or None,
                        execution_mode=execution_mode,
                        execution_warning=execution_warning,
                    )
                )
                return StrategyAutofixLoopResult(
                    success=True,
                    completed_reason="backtest_has_trades",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            # Exhausted fix rounds
            if round_index > self._max_fix_iterations:
                iterations.append(
                    StrategyAutofixIteration(
                        round_index=round_index,
                        backtest_status=str(backtest_result.get("status") or ""),
                        total_trades=total_trades,
                        record_id=str(backtest_result.get("record_id") or "") or None,
                        error=error_text,
                        execution_mode=execution_mode,
                        execution_warning=execution_warning,
                    )
                )
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="max_fix_iterations_reached",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            # No proposal generator available
            if self._generate_fix_proposal is None:
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="proposal_generator_unavailable",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            # Generate fix proposal
            await _progress(f"Autofix round {round_index}: asking LLM to fix code...")
            proposal_generator = (
                self._generate_fast_fix_proposal
                if round_index == 1 and self._generate_fast_fix_proposal is not None
                else self._generate_fix_proposal
            )
            # Collect errors from previous rounds to avoid repeating them
            _prev_errors = [it.error for it in iterations if it.error]
            proposal_payload = await proposal_generator(
                chat_session_id=chat_session_id,
                user_id=user_id,
                strategy=current_strategy,
                strategy_code=current_code,
                backtest_result=backtest_result,
                user_request=user_request,
                round_index=round_index,
                on_progress=on_progress,
                previous_errors=_prev_errors,
            )
            if not proposal_payload or not proposal_payload.get("proposed_code"):
                iterations.append(
                    StrategyAutofixIteration(
                        round_index=round_index,
                        backtest_status=str(backtest_result.get("status") or ""),
                        total_trades=total_trades,
                        record_id=str(backtest_result.get("record_id") or "") or None,
                        error="no_fix_proposal_generated",
                        execution_mode=execution_mode,
                        execution_warning=execution_warning,
                        llm_dialogue=(
                            proposal_payload.get("transcript")
                            if isinstance(proposal_payload, dict)
                            else None
                        ),
                    )
                )
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="no_fix_proposal_generated",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            await _progress(f"Autofix round {round_index}: applying fixed code...")
            # Persist proposal
            proposal = await self._strategy_chat_service.create_strategy_code_proposal_for_chat(
                chat_session_id=chat_session_id,
                user_id=user_id,
                title=proposal_payload.get("title"),
                summary=proposal_payload.get("summary"),
                proposed_code=proposal_payload["proposed_code"],
            )
            if proposal is None:
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="proposal_persist_failed",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            # Apply proposal
            applied = await self._strategy_chat_service.apply_strategy_code_proposal(
                strategy_id=current_strategy.id,
                proposal_id=proposal.id,
                user_id=user_id,
            )
            if applied is None:
                return StrategyAutofixLoopResult(
                    success=False,
                    completed_reason="proposal_apply_failed",
                    iterations=iterations,
                    final_total_trades=total_trades,
                    final_strategy_id=current_strategy.id,
                    final_proposal_id=latest_proposal_id,
                )

            latest_proposal_id = proposal.id
            iterations.append(
                StrategyAutofixIteration(
                    round_index=round_index,
                    backtest_status=str(backtest_result.get("status") or ""),
                    total_trades=total_trades,
                    record_id=str(backtest_result.get("record_id") or "") or None,
                    error=error_text,
                    execution_mode=execution_mode,
                    execution_warning=execution_warning,
                    proposal_id=proposal.id,
                    proposal_title=proposal.title,
                    proposal_summary=proposal.summary,
                    llm_dialogue=proposal_payload.get("transcript"),
                )
            )

        return StrategyAutofixLoopResult(
            success=False,
            completed_reason="unexpected_loop_exit",
            iterations=iterations,
            final_strategy_id=strategy.id,
            final_proposal_id=latest_proposal_id,
        )


# ── Real adapters (wired at startup) ────────────────────────────────────

async def _run_strategy_backtest_once(
    *,
    strategy: Any,
) -> dict[str, Any]:
    """Run a single backtest using the real BacktestRunner."""
    from bitget_agent.services.trading.backtest_runner import BacktestRunner

    runner = BacktestRunner()
    return await runner.run(
        strategy_id=str(strategy.id),
        symbol="BTC/USDT",
        timeframe="1d",
        start_date="",
        end_date="",
        initial_capital=10000.0,
        trade_size="0.01",
    )


async def _generate_fix_proposal_from_backtest(
    *,
    chat_session_id: UUID,
    user_id: UUID,
    strategy: Any,
    strategy_code: str,
    backtest_result: dict[str, Any],
    user_request: str,
    round_index: int,
    fix_style: str = "iterative",
    on_progress: Callable[[str], Awaitable[None]] | None = None,
    previous_errors: list[str] | None = None,
) -> dict[str, str] | None:
    """Generate a strategy code fix proposal using LLM chat_stream for real-time thinking."""
    import json

    from bitget_agent.api.v1.chat import _parse_strategy_chat_response
    from bitget_agent.llm.service import LLMService

    llm = LLMService.from_settings()
    logger.info(
        "strategy_autofix_generation_started",
        round_index=round_index,
        strategy_id=str(getattr(strategy, "id", "")) or None,
        current_code_len=len(strategy_code or ""),
    )
    if llm is None:
        logger.warning("strategy_autofix_llm_unavailable", round_index=round_index)
        diagnostics = _format_backtest_diagnostics(backtest_result)
        return _build_heuristic_fix_proposal(
            strategy_code=strategy_code,
            backtest_result=backtest_result,
            round_index=round_index,
            transcript=(
                f"## Autofix Round {round_index}\n"
                "\n### Backtest Diagnostics\n"
                f"{diagnostics}\n\n"
                "- LLM service unavailable.\n"
                "- Switched to local heuristic fallback."
            ),
        )

    diagnostics = _format_backtest_diagnostics(backtest_result)
    core_instruction = (
        "修复代码，使其能够在 NautilusTrader 正常运行，然后把代码贴上去。\n"
    )
    # ── Error MUST be addressed — put it FIRST ──
    error_text = str(backtest_result.get("error") or "").strip()
    # Also check execution_warning which may contain type errors
    exec_warn = str(backtest_result.get("execution_warning") or "").strip()
    if exec_warn and exec_warn not in error_text:
        error_text = f"{error_text}\n{exec_warn}".strip()
    logger.info("strategy_autofix_diagnostics", round_index=round_index,
                error=error_text[:200] if error_text else None,
                backtest_status=str(backtest_result.get("status") or ""))
    error_block = ""
    if error_text:
        error_block = (
            "STOP. The strategy has a RUNTIME ERROR. You must fix this error first.\n"
            f"ERROR: {error_text}\n"
            "Fix ONLY this error. Do NOT adjust parameters. Do NOT change signal logic.\n"
            "Find the line that causes this error and fix the type mismatch or wrong argument.\n"
            "Only AFTER fixing the error should you consider other changes.\n"
        )

    # Build round history to avoid repeating same mistakes
    history_block = ""
    if previous_errors:
        history_block = "=== PREVIOUS ROUND ERRORS (do NOT repeat these fixes) ===\n"
        for i, prev_err in enumerate(previous_errors, 1):
            history_block += f"Round {i} error: {prev_err}\n"
        history_block += "=== END PREVIOUS ERRORS ===\n\n"

    if fix_style == "fast":
        prompt = (
            error_block  # Error goes FIRST, before everything
            + history_block
            + core_instruction
            + "You are performing a one-shot Codex-style repair of a trading strategy.\n"
            f"Round: {round_index}\n"
            f"Original user request: {user_request}\n"
            + "Backtest diagnostics:\n"
            f"{diagnostics}\n"
            f"Backtest result: {json.dumps(backtest_result, ensure_ascii=False)}\n"
            "The full current saved strategy code is provided below.\n"
            "Analyze the full strategy once, identify all likely root causes together, "
            "and directly return a fully revised strategy_code.\n"
            "Fix execution/import/runtime problems first if present. "
            "Then fix overly strict entry logic, indicator gating, and obvious parameter issues in the same pass.\n"
            "Do not ask for more data. Do not wait for another backtest before making changes. "
            "Do not claim the code was truncated, missing, or needs to be regenerated from scratch.\n"
            "Modify strategy_code only. Return a concise explanation plus a single "
            "<strategy_code_proposal> block with full code.\n"
            f"Current code:\n{strategy_code}"
        )
    else:
        prompt = (
            error_block  # Error goes FIRST
            + history_block
            + core_instruction
            + "You are fixing a strategy that just failed to produce at least one trade.\n"
            f"Round: {round_index}\n"
            f"Original user request: {user_request}\n"
            + "Backtest diagnostics:\n"
            f"{diagnostics}\n"
            f"Backtest result: {json.dumps(backtest_result, ensure_ascii=False)}\n"
            "The full current saved strategy code is provided below.\n"
            "If the backtest shows execution warnings or import/runtime errors, fix those first.\n"
            "If the strategy executed but produced zero trades, loosen or correct the entry logic.\n"
            "Do not claim the code was truncated, missing, or needs to be regenerated from scratch.\n"
            "Improve the current saved strategy code based on this backtest result.\n"
            "Do not rewrite from scratch unless absolutely necessary.\n"
            "Modify strategy_code only. Return a normal explanation plus a single "
            "<strategy_code_proposal> block with full code.\n"
            f"Current code:\n{strategy_code}"
        )

    # Stream LLM response for real-time thinking display
    first_text = ""
    full_fix_reasoning = ""
    async for chunk in llm.chat_stream(
        [{"role": "system", "content": prompt}],
        max_tokens=8192,
    ):
        delta = getattr(chunk, "content", "") or ""
        raw = getattr(chunk, "raw_delta", None) or {}
        if isinstance(raw, dict):
            r = raw.get("reasoning_content", "") or ""
            if r and on_progress:
                full_fix_reasoning += r
                await on_progress(full_fix_reasoning)
        if delta:
            first_text += delta
    logger.info(
        "strategy_autofix_first_response_received",
        round_index=round_index,
        strategy_id=str(getattr(strategy, "id", "")) or None,
        response_len=len(first_text),
        response_excerpt=first_text[:500],
    )
    _clean, _description_update, code_proposal = _parse_strategy_chat_response(first_text)
    if code_proposal and code_proposal.get("proposed_code"):
        # Strip markdown fences that LLM may include
        code = code_proposal["proposed_code"]
        code = code.replace("```python", "").replace("```", "").strip()
        code_proposal["proposed_code"] = code
        code_proposal["transcript"] = _build_llm_dialogue_markdown(
            round_index=round_index,
            diagnostics=diagnostics,
            first_response=first_text,
        )
        logger.info(
            "strategy_autofix_first_response_parsed",
            round_index=round_index,
            strategy_id=str(getattr(strategy, "id", "")) or None,
            proposal_title=code_proposal.get("title"),
            proposal_code_len=len(code_proposal.get("proposed_code") or ""),
        )
        return code_proposal

    fallback_code = _extract_fallback_strategy_code(first_text)
    logger.info(
        "strategy_autofix_first_response_unparsed",
        round_index=round_index,
        strategy_id=str(getattr(strategy, "id", "")) or None,
        fallback_code_found=bool(fallback_code),
    )
    if not fallback_code:
        retry_prompt = (
            "Your previous reply did not include a parseable strategy code proposal.\n"
            "Reply again with ONLY one <strategy_code_proposal> block.\n"
            "Do not include any explanation outside the block.\n"
            "Inside it, include:\n"
            "<title>Short proposal title</title>\n"
            "<summary>What changed and why</summary>\n"
            "<code>\n"
            "# full strategy code here\n"
            "</code>\n"
            f"Previous reply:\n{first_text}"
        )
        retry_resp = await llm.chat(
            [{"role": "system", "content": retry_prompt}],
            max_tokens=8192,
        )
        retry_text = retry_resp.get("content", "") if isinstance(retry_resp, dict) else str(retry_resp)
        if not retry_text and isinstance(retry_resp, dict):
            retry_text = retry_resp.get("reasoning_content", "") or ""
        logger.info(
            "strategy_autofix_retry_response_received",
            round_index=round_index,
            strategy_id=str(getattr(strategy, "id", "")) or None,
            response_len=len(retry_text),
            response_excerpt=retry_text[:500],
        )
        retry_clean, _retry_description_update, retry_proposal = _parse_strategy_chat_response(
            retry_text
        )
        if retry_proposal and retry_proposal.get("proposed_code"):
            retry_proposal["transcript"] = _build_llm_dialogue_markdown(
                round_index=round_index,
                diagnostics=diagnostics,
                first_response=first_text,
                retry_response=retry_text,
            )
            logger.info(
                "strategy_autofix_retry_response_parsed",
                round_index=round_index,
                strategy_id=str(getattr(strategy, "id", "")) or None,
                proposal_title=retry_proposal.get("title"),
                proposal_code_len=len(retry_proposal.get("proposed_code") or ""),
            )
            return retry_proposal
        fallback_code = _extract_fallback_strategy_code(retry_text)
        logger.info(
            "strategy_autofix_retry_response_unparsed",
            round_index=round_index,
            strategy_id=str(getattr(strategy, "id", "")) or None,
            fallback_code_found=bool(fallback_code),
        )
        if not fallback_code:
            logger.warning(
                "strategy_autofix_no_parseable_proposal",
                round_index=round_index,
                strategy_id=str(getattr(strategy, "id", "")) or None,
                first_response_excerpt=first_text[:500],
                retry_response_excerpt=retry_text[:500],
            )
            heuristic = _build_heuristic_fix_proposal(
                strategy_code=strategy_code,
                backtest_result=backtest_result,
                round_index=round_index,
                transcript=_build_llm_dialogue_markdown(
                    round_index=round_index,
                    diagnostics=diagnostics,
                    first_response=first_text,
                    retry_response=retry_text,
                    note="No parseable strategy code proposal was returned, so local heuristic fallback was used.",
                ),
            )
            logger.info(
                "strategy_autofix_heuristic_fallback_result",
                round_index=round_index,
                strategy_id=str(getattr(strategy, "id", "")) or None,
                heuristic_generated=heuristic is not None,
                heuristic_code_len=len((heuristic or {}).get("proposed_code") or ""),
            )
            return heuristic
        fallback_summary = (retry_clean or "").strip() or (
            "Auto-generated fallback proposal extracted from the retry response."
        )
        logger.info(
            "strategy_autofix_retry_fallback_code_used",
            round_index=round_index,
            strategy_id=str(getattr(strategy, "id", "")) or None,
            fallback_code_len=len(fallback_code),
        )
        return {
            "title": f"Auto fix round {round_index}",
            "summary": fallback_summary[:1000],
            "proposed_code": fallback_code,
            "transcript": _build_llm_dialogue_markdown(
                round_index=round_index,
                diagnostics=diagnostics,
                first_response=first_text,
                retry_response=retry_text,
            ),
        }

    fallback_summary = (_clean or "").strip() or (
        "Auto-generated fallback proposal extracted from the assistant response."
    )
    logger.info(
        "strategy_autofix_first_fallback_code_used",
        round_index=round_index,
        strategy_id=str(getattr(strategy, "id", "")) or None,
        fallback_code_len=len(fallback_code),
    )
    return {
        "title": f"Auto fix round {round_index}",
        "summary": fallback_summary[:1000],
        "proposed_code": fallback_code,
        "transcript": _build_llm_dialogue_markdown(
            round_index=round_index,
            diagnostics=diagnostics,
            first_response=first_text,
        ),
    }


async def _generate_fast_fix_proposal_from_backtest(
    *,
    chat_session_id: UUID,
    user_id: UUID,
    strategy: Any,
    strategy_code: str,
    backtest_result: dict[str, Any],
    user_request: str,
    round_index: int,
    on_progress: Callable[[str], Awaitable[None]] | None = None,
    previous_errors: list[str] | None = None,
) -> dict[str, str] | None:
    """Generate a one-shot comprehensive fix proposal before iterative retries."""
    return await _generate_fix_proposal_from_backtest(
        chat_session_id=chat_session_id,
        user_id=user_id,
        strategy=strategy,
        strategy_code=strategy_code,
        backtest_result=backtest_result,
        user_request=user_request,
        round_index=round_index,
        fix_style="fast",
        on_progress=on_progress,
        previous_errors=previous_errors,
    )


async def _complete_autofix_llm_text(*, agent: Any, prompt: str) -> str:
    """Call the underlying LLM directly with tools disabled for autofix."""
    from bitget_agent.llm import ChatMessage

    llm = getattr(agent, "llm", None)
    if llm is None:
        return ""
    response = await llm.complete(
        [
            ChatMessage.system(
                "You are editing trading strategy code. "
                "Do not ask the user questions. "
                "Do not call tools. "
                "Reply directly with the requested content."
            ),
            ChatMessage.user(prompt),
        ],
        task="chat",
        temperature=0.2,
        max_tokens=8000,
        tool_choice="none",
        thinking={"type": "disabled"},
        enable_thinking=False,
    )
    return (response.content or "").strip()


def _build_heuristic_fix_proposal(
    *,
    strategy_code: str,
    backtest_result: dict[str, Any],
    round_index: int,
    transcript: str | None = None,
) -> dict[str, str] | None:
    """Build a local fallback proposal when the model yields no parseable code."""
    patched = strategy_code or ""
    if not patched.strip():
        logger.warning(
            "strategy_autofix_heuristic_empty_code",
            round_index=round_index,
        )
        return None

    changes: list[str] = []

    patched, changed = _replace_config_number(
        patched,
        "fast_period",
        lambda current: 20 if current <= 1 else max(5, min(int(current), 20)),
    )
    if changed:
        changes.append("reset fast_period to a tradeable EMA window")

    slow_value = _read_config_number(patched, "slow_period")
    fast_value = _read_config_number(patched, "fast_period")
    if slow_value is not None:
        target_slow = slow_value
        if fast_value is not None and slow_value <= fast_value:
            target_slow = max(int(fast_value) + 20, 60)
        elif round_index >= 2:
            target_slow = max(int(min(slow_value, 60)), 30)
        patched, changed = _replace_config_number(
            patched,
            "slow_period",
            lambda _current: target_slow,
        )
        if changed:
            changes.append("widened the slow EMA so trend crossover can form")

    patched, changed = _replace_config_number(
        patched,
        "donchian_period",
        lambda current: max(10, min(int(current), 20)),
    )
    if changed:
        changes.append("reduced the Donchian lookback to make breakouts easier to trigger")

    patched, changed = _replace_config_number(
        patched,
        "price_threshold",
        lambda _current: 0.0,
    )
    if changed:
        changes.append("removed the price threshold gate")

    patched, changed = _replace_config_number(
        patched,
        "adx_threshold",
        lambda current: max(10, min(int(current), 18)),
    )
    if changed:
        changes.append("lowered ADX confirmation to admit more setups")

    patched, changed = _replace_config_number(
        patched,
        "volume_multiplier",
        lambda current: 1.0 if float(current) > 1.0 else float(current),
    )
    if changed:
        changes.append("relaxed the volume filter")

    exact_replacements = {
        "breakout_up = close > self._highest_high if self._highest_high else False":
            "breakout_up = high_val >= self._highest_high if self._highest_high else False",
        "breakout_down = close < self._lowest_low if self._lowest_low else False":
            "breakout_down = low_val <= self._lowest_low if self._lowest_low else False",
    }
    for before, after in exact_replacements.items():
        if before in patched:
            patched = patched.replace(before, after)
            changes.append("fixed breakout comparisons that could never trigger entries")

    if patched == strategy_code:
        logger.warning(
            "strategy_autofix_heuristic_no_changes",
            round_index=round_index,
            total_trades=(
                backtest_result.get("metrics", {}).get("total_trades", 0)
                if isinstance(backtest_result.get("metrics"), dict)
                else backtest_result.get("total_trades", 0)
            ),
        )
        return None

    metrics = backtest_result.get("metrics")
    total_trades = (
        metrics.get("total_trades", 0)
        if isinstance(metrics, dict)
        else backtest_result.get("total_trades", 0)
    )
    summary = "; ".join(dict.fromkeys(changes)) or "applied a local zero-trade fallback"
    logger.info(
        "strategy_autofix_heuristic_generated",
        round_index=round_index,
        total_trades=total_trades,
        change_count=len(dict.fromkeys(changes)),
        patched_code_len=len(patched),
    )
    return {
        "title": f"Heuristic autofix round {round_index}",
        "summary": (
            f"No parseable model proposal was returned after a zero-trade backtest "
            f"(total_trades={total_trades}). {summary}."
        )[:1000],
        "proposed_code": patched,
        "transcript": transcript
        or (
            f"## Autofix Round {round_index}\n"
            "- No parseable model proposal was returned.\n"
            f"- Local heuristic fallback changed: {summary}."
        ),
    }


def _build_llm_dialogue_markdown(
    *,
    round_index: int,
    diagnostics: str | None = None,
    first_response: str,
    retry_response: str | None = None,
    note: str | None = None,
) -> str:
    """Render the autofix LLM exchange as markdown for the frontend thinking panel."""
    sections = [f"## Autofix Round {round_index}"]
    if diagnostics:
        sections.extend(["", "### Backtest Diagnostics", diagnostics.strip()])
    sections.extend(["", "### LLM Response 1", first_response.strip() or "(empty)"])
    if retry_response is not None:
        sections.extend(["", "### LLM Response 2", retry_response.strip() or "(empty)"])
    if note:
        sections.extend(["", "### System Note", note])
    return "\n".join(sections).strip()


def _format_backtest_diagnostics(backtest_result: dict[str, Any]) -> str:
    """Build a concise diagnostics summary for autofix prompts and transcript."""
    metrics = backtest_result.get("metrics")
    metrics_dict = metrics if isinstance(metrics, dict) else {}
    post_backtest = (
        backtest_result.get("post_backtest")
        if isinstance(backtest_result.get("post_backtest"), dict)
        else {}
    )
    total_trades = (
        metrics_dict.get("total_trades", backtest_result.get("total_trades", 0))
        if metrics_dict
        else backtest_result.get("total_trades", 0)
    )
    execution_mode = str(
        metrics_dict.get("execution_mode", backtest_result.get("execution_mode", "")) or ""
    ).strip()
    execution_warning = str(
        metrics_dict.get("execution_warning", backtest_result.get("execution_warning", "")) or ""
    ).strip()
    error_text = str(backtest_result.get("error") or "").strip()
    main_risks = post_backtest.get("main_risks") if isinstance(post_backtest.get("main_risks"), list) else []
    next_moves = (
        post_backtest.get("suggested_next_moves")
        if isinstance(post_backtest.get("suggested_next_moves"), list)
        else []
    )

    lines = [
        f"- Status: {str(backtest_result.get('status') or '-').strip() or '-'}",
        f"- Total Trades: {total_trades}",
    ]
    if execution_mode:
        lines.append(f"- Execution Mode: {execution_mode}")
    if execution_warning:
        lines.append(f"- Execution Warning: {execution_warning}")
    if error_text:
        lines.append(f"- Error: {error_text}")
    for risk in main_risks[:3]:
        lines.append(f"- Main Risk: {risk}")
    for move in next_moves[:3]:
        lines.append(f"- Suggested Next Move: {move}")
    return "\n".join(lines)


def _extract_fallback_strategy_code(response_text: str) -> str | None:
    """Extract strategy code when the model omits the expected XML wrapper."""
    text = (response_text or "").strip()
    if not text:
        return None

    fenced_blocks = re.findall(
        r"```(?:python)?\s*(.*?)\s*```",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    for block in reversed(fenced_blocks):
        candidate = block.strip()
        if _looks_like_strategy_code(candidate):
            return candidate

    if _looks_like_strategy_code(text):
        return text
    return None


def _read_config_number(source: str, field_name: str) -> float | None:
    """Read a simple numeric StrategyConfig default from source."""
    match = re.search(
        rf"(^\s*{re.escape(field_name)}\s*:\s*[^=\n]+\=\s*)([-+]?\d+(?:\.\d+)?)",
        source,
        re.MULTILINE,
    )
    if not match:
        return None
    try:
        return float(match.group(2))
    except (TypeError, ValueError):
        return None


def _replace_config_number(
    source: str,
    field_name: str,
    transform: Callable[[float], float | int],
) -> tuple[str, bool]:
    """Replace one numeric StrategyConfig default in source if the value changes."""
    pattern = re.compile(
        rf"(^\s*{re.escape(field_name)}\s*:\s*[^=\n]+\=\s*)([-+]?\d+(?:\.\d+)?)",
        re.MULTILINE,
    )
    match = pattern.search(source)
    if not match:
        return source, False
    current_raw = match.group(2)
    try:
        current_value = float(current_raw)
    except (TypeError, ValueError):
        return source, False
    target_value = transform(current_value)
    if float(target_value) == current_value:
        return source, False
    replacement_value = (
        str(int(target_value))
        if isinstance(target_value, int) or float(target_value).is_integer()
        else str(float(target_value))
    )
    updated = pattern.sub(
        lambda match: f"{match.group(1)}{replacement_value}",
        source,
        count=1,
    )
    return updated, updated != source


def _looks_like_strategy_code(text: str) -> bool:
    """Heuristic for full Python strategy code emitted without XML tags."""
    stripped = (text or "").strip()
    if not stripped:
        return False
    return (
        "class " in stripped
        and "StrategyConfig" in stripped
        and "Strategy" in stripped
        and ("def on_bar" in stripped or "def on_start" in stripped)
    )


def build_strategy_chat_backtest_loop_service() -> StrategyChatBacktestLoopService:
    """Build the real loop service wired to BacktestRunner and agent controller."""
    from bitget_agent.services.trading.strategy_chat_service import (
        get_strategy_chat_service,
    )

    strategy_chat_service = get_strategy_chat_service()
    return StrategyChatBacktestLoopService(
        strategy_chat_service=strategy_chat_service,
        run_backtest_once=_run_strategy_backtest_once,
        generate_fast_fix_proposal=_generate_fast_fix_proposal_from_backtest,
        generate_fix_proposal=_generate_fix_proposal_from_backtest,
    )
