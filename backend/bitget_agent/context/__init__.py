"""Context management for the agent runtime.

Typed sources, cost-function budgeting, and attachments-first rendering.
The :class:`ContextManager` is the single entry point for per-turn
context assembly.
"""

from bitget_agent.context.artifact_error_tracker import ArtifactErrorTracker
from bitget_agent.context.budget import MinimiseResult, minimise
from bitget_agent.context.cache import SourceCache
from bitget_agent.context.file_state import FileState
from bitget_agent.context.ledger import ContextLedger, LedgerRow
from bitget_agent.context.manager import ContextManager
from bitget_agent.context.recipe import ContextRecipe, RecipeEntry, get_recipe
from bitget_agent.context.sources.base import ContextSource, ResolveContext
from bitget_agent.context.types import (
    AttachmentKind,
    ContextBlock,
    ContextScope,
    EnvironmentSnapshot,
    FileReadRecord,
    ProjectMemoryOrigin,
    ProjectMemorySource,
    RenderTarget,
    TurnContext,
    WorkingSetEntry,
)
from bitget_agent.context.working_set import WorkingSet

__all__ = [
    "ArtifactErrorTracker",
    "AttachmentKind",
    "ContextBlock",
    "ContextLedger",
    "ContextManager",
    "ContextRecipe",
    "ContextScope",
    "ContextSource",
    "EnvironmentSnapshot",
    "FileReadRecord",
    "FileState",
    "LedgerRow",
    "MinimiseResult",
    "ProjectMemoryOrigin",
    "ProjectMemorySource",
    "RecipeEntry",
    "RenderTarget",
    "ResolveContext",
    "SourceCache",
    "TurnContext",
    "WorkingSet",
    "WorkingSetEntry",
    "get_recipe",
    "minimise",
]
