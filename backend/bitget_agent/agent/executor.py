"""Agent-layer re-exports.

Historically ``bitget_agent.agent.executor`` housed a bespoke tool
dispatcher. It has since been collapsed into the single
:class:`bitget_agent.tools.executor.ToolExecutor` used by every entrypoint
(agents, subagents, plan-execute loops, workflow nodes). This module
survives purely as a stable import surface so downstream code keeps
working.

What lives here now:

* The unified tool-layer dispatcher
  (:class:`ToolExecutor`, :class:`ExecutionResult`,
  :class:`AggregatedResult`, :class:`ExecutorToolCall`,
  :func:`get_executor`).
* The agent-side result / recovery helpers
  (:class:`ResultProcessor`, :class:`ErrorRecovery`).
* The canonical :class:`ToolUseContext` and the new
  :class:`QueryEngine` / :func:`query` entry points.
* The sub-agent fork surface (:func:`fork_subagent`,
  :class:`AgentTool`).
* Tool-layer error types (:class:`ToolExecutionError`,
  :class:`ToolTimeoutError`, :class:`ToolValidationError`).

.. note::
    Prefer importing from the canonical modules in new code:
    ``bitget_agent.tools.executor`` for dispatching,
    ``bitget_agent.agent.query_engine`` for the turn loop,
    ``bitget_agent.agent.subagent`` for sub-agent forking,
    ``bitget_agent.agent.recovery`` for result / error helpers.
    The aliases in this module are kept only to avoid breaking
    existing ``from bitget_agent.agent.executor import X`` lines.
"""

from __future__ import annotations

from bitget_agent.agent.query import QueryParams, query
from bitget_agent.agent.query_engine import QueryEngine, QueryEngineConfig, SDKMessage
from bitget_agent.agent.recovery import ErrorRecovery, RecoveryHandler, ResultProcessor
from bitget_agent.agent.subagent import AgentTool, fork_subagent
from bitget_agent.agent.tool_use_context import ToolUseContext
from bitget_agent.agent.transitions import (
    Continue,
    ContinueReason,
    Terminal,
    TerminalReason,
)
from bitget_agent.exceptions.tool import (
    ToolExecutionError,
    ToolTimeoutError,
    ToolValidationError,
)
from bitget_agent.tools.executor import (
    AggregatedResult,
    ExecutionResult,
    ToolCall as ExecutorToolCall,
    ToolExecutor,
    get_executor,
)

__all__ = [
    # Dispatch
    "ToolExecutor",
    "ExecutionResult",
    "AggregatedResult",
    "ExecutorToolCall",
    "get_executor",
    # Recovery / normalisation
    "ResultProcessor",
    "ErrorRecovery",
    "RecoveryHandler",
    # Query loop surface
    "QueryEngine",
    "QueryEngineConfig",
    "SDKMessage",
    "QueryParams",
    "query",
    "ToolUseContext",
    "Terminal",
    "TerminalReason",
    "Continue",
    "ContinueReason",
    # Sub-agent delegation
    "fork_subagent",
    "AgentTool",
    # Errors
    "ToolExecutionError",
    "ToolTimeoutError",
    "ToolValidationError",
]
