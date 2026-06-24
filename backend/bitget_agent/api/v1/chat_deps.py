"""Shared dependencies for the chat API endpoints."""

from __future__ import annotations

import logging
import time
from typing import Annotated

from fastapi import Depends

from bitget_agent.services.chat import ChatService, get_chat_service

logger = logging.getLogger(__name__)

ChatSvc = Annotated[ChatService, Depends(get_chat_service)]


class _FilteredToolRegistry:
    """Wraps a ToolRegistry to exclude specified tool names.

    Used for Chat-First strategy sessions where ``generate_trading_strategy``
    should be hidden from the LLM so it outputs code directly in chat.
    """

    def __init__(self, registry: object, disabled_names: list[str]) -> None:
        self._registry = registry
        self._disabled = set(disabled_names)
        # Clear any cached tool schemas that may include disabled tools
        if hasattr(registry, '_llm_tool_schema_cache'):
            registry._llm_tool_schema_cache.clear()  # type: ignore[attr-defined]

    def find_by_name(self, name: str) -> object | None:
        if name in self._disabled:
            return None
        return self._registry.find_by_name(name)  # type: ignore[attr-defined]

    def get_tools_for_llm(self, **kwargs: object) -> list[dict[str, object]]:
        tools: list[dict[str, object]] = self._registry.get_tools_for_llm(**kwargs)  # type: ignore[attr-defined]
        return [t for t in tools if t.get("name") not in self._disabled]

    def list_tools(self) -> list[object]:
        return [t for t in self._registry.list_tools()  # type: ignore[attr-defined]
                if getattr(t, 'name', '') not in self._disabled]

    def get_enabled_tools(self) -> list[object]:
        return [t for t in self._registry.get_enabled_tools()  # type: ignore[attr-defined]
                if getattr(t, 'name', '') not in self._disabled]

    def __getattr__(self, name: str) -> object:
        return getattr(self._registry, name)


def build_agent_controller(
    disabled_tools: list[str] | None = None,
    extra_system_prompt: str = "",
):  # type: ignore[return]
    """Build an :class:`AgentController` wired to the running services.

    Returns ``None`` when the LLM service is unavailable so callers can
    gracefully degrade.

    Args:
        disabled_tools: Optional list of tool names to exclude from the agent.
            Used for Chat-First strategy sessions to disable
            ``generate_trading_strategy`` so the LLM outputs code directly.
        extra_system_prompt: Appended to the agent's system prompt. Used for
            Chat-First sessions to inject NT_API_REFERENCE and MODE SHIFT.
    """
    started = time.perf_counter()
    status_label = "success"
    try:
        from bitget_agent.agent.controller import AgentController, AgentConfig
        from bitget_agent.agent.hooks import HookManager, create_default_hooks
        from bitget_agent.agent.planner import TaskPlanner
        from bitget_agent.services.runtime import get_service_manager
        from bitget_agent.tools.base import ToolPermissionContext
        from bitget_agent.tools.executor import ToolExecutor
        from bitget_agent.tools.registry import get_registry

        sm = get_service_manager()
        if sm.llm_service is None:
            return None

        registry = get_registry()
        # Chat-First: wrap registry to exclude deprecated tools
        if disabled_tools:
            registry = _FilteredToolRegistry(registry, disabled_tools)

        # Shared with AgentController so deny/allow rules apply on the QueryEngine
        # tool path (executor enforces only when permission_context is set).
        permission_context = ToolPermissionContext()
        executor = ToolExecutor(
            registry=registry,
            service_manager=sm,
            permission_context=permission_context,
        )
        planner = TaskPlanner(
            llm=sm.llm_service,
            agent_memory=sm.agent_memory,
            rule_engine=sm.rule_engine,
        )

        workflow_engine = None
        try:
            from bitget_agent.workflow import WorkflowExecutor
            workflow_engine = WorkflowExecutor()
        except Exception:
            pass

        hook_manager = HookManager()
        for hook in create_default_hooks(sm.agent_memory):
            hook_manager.register(hook)

        config = AgentConfig(enable_streaming=True)
        if extra_system_prompt:
            config.extra_system_prompt = extra_system_prompt
        controller = AgentController(
            llm=sm.llm_service,
            tools=registry,
            agent_memory=sm.agent_memory,
            session_manager=sm.session_manager,
            planner=planner,
            executor=executor,
            workflow_engine=workflow_engine,
            hook_manager=hook_manager,
            config=config,
            permission_context=permission_context,
        )
        return controller
    except Exception as exc:
        status_label = "error"
        logger.debug("agent_controller_unavailable: %s", exc)
        return None
    finally:
        try:
            from bitget_agent.utils.metrics import get_metrics

            get_metrics().record_agent_turn_phase(
                "build_agent_controller",
                time.perf_counter() - started,
                status=status_label,
            )
        except Exception:
            logger.debug("agent_controller_metrics_failed", exc_info=True)
