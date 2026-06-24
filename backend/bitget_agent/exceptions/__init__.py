"""Exception hierarchy for BitgetAgent."""

from bitget_agent.exceptions.auth import (
    AuthenticationError,
    AuthorizationError,
    InsufficientPermissionsError,
    InvalidTokenError,
    TokenExpiredError,
)
from bitget_agent.exceptions.base import (
    ConfigurationError,
    ResourceConflictError,
    ResourceNotFoundError,
    ValidationError,
    BitgetAgentError,
)
from bitget_agent.exceptions.llm import (
    LLMRateLimitError,
    LLMServiceError,
    LLMTimeoutError,
    ModelNotFoundError,
)
from bitget_agent.exceptions.rule import (
    RuleError,
    RuleEvaluationError,
    RuleLoadError,
    RuleSetNotFoundError,
    RuleValidationError,
)
from bitget_agent.exceptions.tool import (
    ToolExecutionError,
    ToolNotFoundError,
    ToolTimeoutError,
    ToolValidationError,
)
from bitget_agent.exceptions.workflow import (
    WorkflowError,
    WorkflowNodeError,
    WorkflowTimeoutError,
    WorkflowValidationError,
)

__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "ConfigurationError",
    "InsufficientPermissionsError",
    "InvalidTokenError",
    "LLMRateLimitError",
    "LLMServiceError",
    "LLMTimeoutError",
    "ModelNotFoundError",
    "ResourceConflictError",
    "ResourceNotFoundError",
    "RuleError",
    "RuleEvaluationError",
    "RuleLoadError",
    "RuleSetNotFoundError",
    "RuleValidationError",
    "TokenExpiredError",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolTimeoutError",
    "ToolValidationError",
    "ValidationError",
    "BitgetAgentError",
    "WorkflowError",
    "WorkflowNodeError",
    "WorkflowTimeoutError",
    "WorkflowValidationError",
]
