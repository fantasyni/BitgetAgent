"""Dedicated prompt management for the agent runtime.

System-prompt assembly flows through :class:`PromptBuilder`, which
delegates to :class:`bitget_agent.context.ContextManager` for source-based
context gathering, cost-function budgeting, and attachments-first
rendering. The system prompt carries identity only; volatile state
(recall, working set, tool history) renders as user-role attachment
messages.
"""

from __future__ import annotations

from bitget_agent.prompts.builder import PromptBuilder, get_prompt_builder
from bitget_agent.prompts.context import PromptContext
from bitget_agent.prompts.registry import PromptRegistry, get_prompt_registry
from bitget_agent.prompts.types import (
    BuiltPrompt,
    LayerResult,
    PromptVariant,
    RenderTarget,
)

__all__ = [
    "BuiltPrompt",
    "LayerResult",
    "PromptBuilder",
    "PromptContext",
    "PromptRegistry",
    "PromptVariant",
    "RenderTarget",
    "get_prompt_builder",
    "get_prompt_registry",
]
