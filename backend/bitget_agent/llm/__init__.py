"""LLM service package with task-based model resolution."""

from bitget_agent.llm.base import (
    ChatMessage,
    EmbeddingResponse,
    LLMProvider,
    LLMResponse,
    MessageRole,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)
from bitget_agent.llm.registry import (
    HealthCheckResult,
    ProviderInfo,
    ProviderRegistry,
    create_default_registry,
)
from bitget_agent.llm.model_registry import ModelRegistry
from bitget_agent.llm.model_spec import ModelCapabilities, ModelSpec, ModelTask, ResolvedModel
from bitget_agent.llm.service import LLMService
from bitget_agent.llm.task_resolver import TaskResolver

__all__ = [
    # Base types
    "ChatMessage",
    "EmbeddingResponse",
    "LLMProvider",
    "LLMResponse",
    "MessageRole",
    "StreamChunk",
    "TokenUsage",
    "ToolCall",
    "ToolDefinition",
    # Registry
    "HealthCheckResult",
    "ProviderInfo",
    "ProviderRegistry",
    "create_default_registry",
    # Task routing
    "ModelCapabilities",
    "ModelRegistry",
    "ModelSpec",
    "ModelTask",
    "ResolvedModel",
    "TaskResolver",
    # Service
    "LLMService",
]
