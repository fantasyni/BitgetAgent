"""Variable service package."""

from bitget_agent.services.variable.service import (
    Variable,
    VariableCreate,
    VariableRead,
    VariableScope,
    VariableService,
    VariableType,
    VariableUpdate,
    get_variable_service,
    init_variable_service,
)

__all__ = [
    "Variable",
    "VariableCreate",
    "VariableRead",
    "VariableScope",
    "VariableService",
    "VariableType",
    "VariableUpdate",
    "get_variable_service",
    "init_variable_service",
]
