"""Concrete :class:`TaskHandler` implementations for each :class:`TaskType`.

Each module in this package exports exactly one handler class; they are
registered with the :class:`TaskManager` during startup via
:mod:`bitget_agent.tasks.registration`.
"""

from __future__ import annotations

from bitget_agent.tasks.handlers.agent_handler import AgentTaskHandler
from bitget_agent.tasks.handlers.batch_handler import BatchTaskHandler
from bitget_agent.tasks.handlers.shell_handler import ShellTaskHandler
from bitget_agent.tasks.handlers.tool_handler import ToolTaskHandler
from bitget_agent.tasks.handlers.workflow_handler import WorkflowTaskHandler

__all__ = [
    "AgentTaskHandler",
    "BatchTaskHandler",
    "ShellTaskHandler",
    "ToolTaskHandler",
    "WorkflowTaskHandler",
]
