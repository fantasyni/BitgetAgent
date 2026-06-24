"""Workflow engine package.

Modular architecture:

- :mod:`bitget_agent.workflow.io` — typed primitives, schema, node-output
  envelope, validation, (de)serialization. Single canonical schema —
  no version migration layer.
- :mod:`bitget_agent.workflow.nodes` — abstract :class:`WorkflowNode` base,
  registry, extension/plugin contract, filesystem + entrypoint loader,
  hot-reload watcher, node replacement registry, and built-in nodes.
- :mod:`bitget_agent.workflow.engine` — async :class:`WorkflowExecutor`,
  dynamic-prompt scheduler, cache strategies + cross-worker provider,
  progress/event registry, structured error taxonomy.
- :mod:`bitget_agent.workflow.queue` — pluggable prompt queue (in-memory).
- :mod:`bitget_agent.workflow.worker` — long-lived worker loop consuming
  the queue and driving the executor.
- :mod:`bitget_agent.workflow.server` — FastAPI router, WebSocket handlers,
  event bus, prompt hooks, pydantic request/response schemas.
- :mod:`bitget_agent.workflow.services` — DB-backed
  :class:`WorkflowService` used by the application layer.
- :mod:`bitget_agent.workflow.registry` — flow document registry backed
  by the ``flows`` table.

Runtime data models (``WorkflowState``, ``WorkflowResult``, ``WorkflowDefinition``,
``NodeExecutionResult``, etc.) live in :mod:`bitget_agent.workflow.base`
and are re-exported here for consumers that want a flat import path.
"""

from __future__ import annotations

from bitget_agent.workflow.base import (
    BranchCondition,
    ConditionExpression,
    ConditionOperator,
    EdgeType,
    NodeExecutionResult,
    NodeType,
    ParallelBranch,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowInput,
    WorkflowOutput,
    WorkflowResult,
    WorkflowState,
    WorkflowStatus,
)
from bitget_agent.workflow.engine import (
    BaseCache,
    BasicCache,
    CacheProvider,
    CacheSet,
    DependencyCycleError,
    DynamicPrompt,
    ExecutionList,
    HierarchicalCache,
    LRUCache,
    NodeExecutionError,
    NodeRunner,
    ProgressEvent,
    ProgressRegistry,
    TopologicalSort,
    ValidationError,
    WorkflowEngineError,
    WorkflowExecutor,
    build_cache_set,
)
from bitget_agent.workflow.registry import FlowWorkflowRegistry
from bitget_agent.workflow.services import WorkflowService
from bitget_agent.workflow.io import (
    IO,
    Hidden,
    HiddenHolder,
    NodeOutput,
    Schema,
    WorkflowDocument,
    export,
    graph_hash,
    load,
    to_json,
    to_yaml,
    validate,
)
from bitget_agent.workflow.nodes import (
    HotReloader,
    NodeExtension,
    NodeRegistry,
    NodeReplaceRegistry,
    NodeReplacement,
    WorkflowNode,
    bootstrap,
    get_registry,
    get_replace_registry,
)
from bitget_agent.workflow.queue import (
    InMemoryPromptQueue,
    PromptHistoryEntry,
    PromptItem,
    PromptQueue,
)

__all__ = [
    # IO
    "IO",
    "Hidden",
    "HiddenHolder",
    "NodeOutput",
    "Schema",
    "WorkflowDocument",
    "export",
    "graph_hash",
    "load",
    "to_json",
    "to_yaml",
    "validate",
    # Nodes
    "HotReloader",
    "NodeExtension",
    "NodeRegistry",
    "NodeReplaceRegistry",
    "NodeReplacement",
    "WorkflowNode",
    "bootstrap",
    "get_registry",
    "get_replace_registry",
    # Engine
    "BaseCache",
    "BasicCache",
    "CacheProvider",
    "CacheSet",
    "DependencyCycleError",
    "DynamicPrompt",
    "ExecutionList",
    "HierarchicalCache",
    "LRUCache",
    "NodeExecutionError",
    "NodeRunner",
    "ProgressEvent",
    "ProgressRegistry",
    "TopologicalSort",
    "ValidationError",
    "WorkflowEngineError",
    "WorkflowExecutor",
    "build_cache_set",
    # Queue
    "InMemoryPromptQueue",
    "PromptHistoryEntry",
    "PromptItem",
    "PromptQueue",
    # Services / registry
    "FlowWorkflowRegistry",
    "WorkflowService",
    # Legacy types (from bitget_agent.workflow.base)
    "BranchCondition",
    "ConditionExpression",
    "ConditionOperator",
    "EdgeType",
    "NodeExecutionResult",
    "NodeType",
    "ParallelBranch",
    "WorkflowDefinition",
    "WorkflowEdge",
    "WorkflowInput",
    "WorkflowOutput",
    "WorkflowResult",
    "WorkflowState",
    "WorkflowStatus",
]
