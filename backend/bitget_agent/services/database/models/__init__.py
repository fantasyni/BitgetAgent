"""Database models for BitgetAgent (standalone local deployment)."""

from bitget_agent.services.database.models.agent_memory import (
    AgentEpisode,
    AgentFact,
    AgentProcedure,
)
from bitget_agent.services.database.models.identity_stub import (
    UserStub,
    WorkspaceStub,
)
from bitget_agent.services.database.models.cron import (
    CronExecutionModel,
    CronJobModel,
    CronJobRead,
)
from bitget_agent.services.database.models.workflow_execution import (
    WorkflowExecution,
    WorkflowExecutionRead,
)
from bitget_agent.services.database.models.base import (
    BaseModel,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDMixin,
    utc_now,
)
from bitget_agent.services.database.models.file import (
    File,
    FileCreate,
    FileRead,
    FileStatus,
    FileType,
    FileUpdate,
)
from bitget_agent.services.database.models.flow import (
    Flow,
    FlowCreate,
    FlowRead,
    FlowStatus,
    FlowType,
    FlowUpdate,
    FlowVersion,
)
from bitget_agent.services.database.models.folder import (
    Folder,
    FolderCreate,
    FolderProjectUpdate,
    FolderRead,
    FolderUpdate,
)
from bitget_agent.services.database.models.coding_project import (
    CodingProject,
    CodingProjectCreate,
    CodingProjectRead,
    CodingProjectRuntimeKind,
    CodingProjectStatus,
    CodingProjectUpdate,
)
from bitget_agent.services.database.models.canvas import (
    CanvasContentType,
    CanvasDocument,
)
from bitget_agent.services.database.models.message import (
    ChatSession,
    Message,
    MessageCreate,
    MessageRead,
    MessageRole,
    MessageStatus,
    SessionCreate,
    SessionRead,
)
from bitget_agent.services.database.models.llm_request_log import LLMRequestLog
from bitget_agent.services.database.models.strategy import Strategy
from bitget_agent.services.database.models.strategy_code_proposal import (
    StrategyCodeProposal,
)
from bitget_agent.services.database.models.strategy_backtest_record import StrategyBacktestRecord
from bitget_agent.services.database.models.task import (
    Task,
    TaskContext,
    TaskCreate,
    TaskPriority,
    TaskRead,
    TaskStatus,
    TaskType,
    TaskUpdate,
    create_task_state_base,
    generate_task_id,
    is_terminal_task_status,
)

__all__ = [
    # Agent memory
    "AgentEpisode",
    "AgentFact",
    "AgentProcedure",
    # Identity stubs
    "UserStub",
    "WorkspaceStub",
    # Cron
    "CronJobModel",
    "CronExecutionModel",
    "CronJobRead",
    # Workflow execution
    "WorkflowExecution",
    "WorkflowExecutionRead",
    # Base
    "BaseModel",
    "TimestampMixin",
    "UUIDMixin",
    "SoftDeleteMixin",
    "utc_now",
    # Flow
    "Flow",
    "FlowVersion",
    "FlowStatus",
    "FlowType",
    "FlowCreate",
    "FlowUpdate",
    "FlowRead",
    # Canvas
    "CanvasContentType",
    "CanvasDocument",
    # Message
    "Message",
    "ChatSession",
    "MessageRole",
    "MessageStatus",
    "MessageCreate",
    "MessageRead",
    "SessionCreate",
    "SessionRead",
    "LLMRequestLog",
    # Task
    "Task",
    "TaskContext",
    "TaskStatus",
    "TaskPriority",
    "TaskType",
    "TaskCreate",
    "TaskUpdate",
    "TaskRead",
    "is_terminal_task_status",
    "generate_task_id",
    "create_task_state_base",
    # File
    "File",
    "FileType",
    "FileStatus",
    "FileCreate",
    "FileUpdate",
    "FileRead",
    # Folder
    "Folder",
    "FolderCreate",
    "FolderUpdate",
    "FolderProjectUpdate",
    "FolderRead",
    # Coding Project
    "CodingProject",
    "CodingProjectCreate",
    "CodingProjectRead",
    "CodingProjectRuntimeKind",
    "CodingProjectStatus",
    "CodingProjectUpdate",
    # Strategy
    "Strategy",
    "StrategyCodeProposal",
    "StrategyBacktestRecord",
]
