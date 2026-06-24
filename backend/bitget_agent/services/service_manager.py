"""Centralised service lifecycle manager"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from bitget_agent.services.base import ServiceState

if TYPE_CHECKING:
    from bitget_agent.config.settings import Settings
    from bitget_agent.cron.manager import CronManager
    from bitget_agent.llm.service import LLMService
    from bitget_agent.mcp.manager import MCPClientManager
    from bitget_agent.memory.agent_memory import AgentMemory
    from bitget_agent.services.canvas.service import CanvasService
    from bitget_agent.services.chat.service import ChatService
    from bitget_agent.services.coding_projects.manager import CodingProjectManager
    from bitget_agent.services.database.service import DatabaseService
    from bitget_agent.services.event.manager import EventManager
    from bitget_agent.services.event.webhook import WebhookEventManager
    from bitget_agent.services.file_processing.service import FileProcessingService
    from bitget_agent.services.session.manager import SessionManager
    from bitget_agent.services.task_manager import TaskManager
    from bitget_agent.services.variable.service import VariableService
    from bitget_agent.workflow.services import WorkflowService

logger = logging.getLogger(__name__)


class ServiceManager:
    """Creates, starts, and stops all application services.

    Standalone local mode — no Redis, no Milvus, no MinIO, no auth.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

        self._db: DatabaseService | None = None
        self._chat: ChatService | None = None
        self._canvas: "CanvasService | None" = None
        self._coding_projects: "CodingProjectManager | None" = None
        self._variable: VariableService | None = None
        self._event: EventManager | None = None
        self._webhook: WebhookEventManager | None = None

        self._llm: Any = None
        self._llm_service: LLMService | None = None
        self._mcp_manager: MCPClientManager | None = None
        self._cron: CronManager | None = None
        self._workflow_service: WorkflowService | None = None
        self._file_processing: FileProcessingService | None = None
        self._rule_engine: Any = None
        self._task_manager: TaskManager | None = None
        self._session_manager: SessionManager | None = None
        self._agent_memory: AgentMemory | None = None

        self._started = False

    @property
    def db(self) -> "DatabaseService | None":
        return self._db

    @property
    def auth(self) -> Any:
        return None

    @property
    def cache(self) -> Any:
        return None

    @property
    def chat(self) -> "ChatService | None":
        return self._chat

    @property
    def canvas(self) -> "CanvasService | None":
        return self._canvas

    @property
    def variable(self) -> "VariableService | None":
        return self._variable

    @property
    def coding_projects(self) -> "CodingProjectManager | None":
        return self._coding_projects

    @property
    def job_queue(self) -> Any:
        return None

    @property
    def file_store(self) -> Any:
        return None

    @property
    def event(self) -> "EventManager | None":
        return self._event

    @property
    def webhook(self) -> "WebhookEventManager | None":
        return self._webhook

    @property
    def redis(self) -> Any:
        return None

    @property
    def redis_client(self) -> Any:
        return None

    @property
    def database_service(self) -> Any:
        return self._db

    @property
    def minio(self) -> Any:
        return None

    @property
    def milvus(self) -> Any:
        return None

    @property
    def llm(self) -> Any:
        return self._llm

    @property
    def llm_service(self) -> "LLMService | None":
        return self._llm_service

    async def reload_llm_service(self) -> None:
        if self._llm_service is None:
            return
        try:
            from bitget_agent.llm.provider_config import reset_provider_config_service

            reset_provider_config_service()
            self._llm_service.reload()
            logger.info(
                "LLMService reloaded with %d provider(s): %s",
                len(self._llm_service.list_providers()),
                self._llm_service.list_providers(),
            )
        except Exception:
            logger.warning("LLMService reload failed", exc_info=True)

    @property
    def mcp_manager(self) -> "MCPClientManager | None":
        return self._mcp_manager

    @property
    def cron(self) -> "CronManager | None":
        return self._cron

    @property
    def workflow_service(self) -> "WorkflowService | None":
        return self._workflow_service

    @property
    def file_processing(self) -> "FileProcessingService | None":
        return self._file_processing

    @property
    def rule_engine(self) -> Any:
        return self._rule_engine

    @property
    def task_manager(self) -> "TaskManager | None":
        return self._task_manager

    @property
    def task_registry(self) -> Any:
        return None

    @property
    def session_manager(self) -> "SessionManager | None":
        return self._session_manager

    @property
    def agent_memory(self) -> "AgentMemory | None":
        return self._agent_memory

    @property
    def is_started(self) -> bool:
        return self._started

    async def start_all(self) -> None:
        if self._started:
            logger.warning("Services already started")
            return

        logger.info("Starting services...")

        await self._start_database()
        await self._start_event()
        await self._start_chat()
        await self._start_canvas()
        await self._start_coding_projects()
        await self._start_variable()
        await self._start_llm()
        await self._start_session_manager()
        await self._start_agent_memory()
        await self._start_rules()
        await self._start_workflow_service()
        await self._start_cron()
        await self._start_task_manager()
        await self._start_file_processing()
        await self._start_mcp_bridge()

        self._started = True
        logger.info("All services started successfully")

    async def stop_all(self) -> None:
        logger.info("Stopping services...")

        await self._stop_mcp_bridge()

        if self._task_manager is not None:
            try:
                await self._task_manager.shutdown()
            except Exception:
                logger.warning("Task manager shutdown error", exc_info=True)

        if self._cron:
            try:
                await self._cron.stop()
            except Exception:
                logger.warning("Cron manager shutdown error", exc_info=True)

        if self._webhook:
            try:
                await self._webhook.stop()
            except Exception:
                logger.warning("Webhook service shutdown error", exc_info=True)

        if self._coding_projects:
            try:
                from bitget_agent.services.coding_projects.manager import (
                    shutdown_coding_projects_service,
                )
                await shutdown_coding_projects_service()
            except Exception:
                logger.warning("Coding-projects service shutdown error", exc_info=True)

        if self._chat:
            try:
                await self._chat.stop()
            except Exception:
                logger.warning("Chat service shutdown error", exc_info=True)

        if self._llm_service:
            try:
                await self._llm_service.aclose()
            except Exception:
                logger.warning("LLM service shutdown error", exc_info=True)

        if self._event:
            try:
                await self._event.stop()
            except Exception:
                logger.warning("Event service shutdown error", exc_info=True)

        if self._db:
            try:
                await self._db.dispose()
            except Exception:
                logger.warning("Database shutdown error", exc_info=True)

        self._started = False
        logger.info("All services stopped")

    async def health_check(self) -> dict[str, Any]:
        results: dict[str, Any] = {"healthy": True, "services": {}}
        services = [
            ("database", self._db),
            ("chat", self._chat),
            ("variable", self._variable),
            ("event", self._event),
        ]
        for name, service in services:
            if service is None:
                results["services"][name] = {"status": "not_initialized"}
                continue
            try:
                if hasattr(service, "health_check"):
                    check = await service.health_check()
                    results["services"][name] = check
                elif hasattr(service, "state"):
                    results["services"][name] = {
                        "status": service.state.value,
                        "healthy": service.state == ServiceState.READY,
                    }
                else:
                    results["services"][name] = {"status": "ok"}
            except Exception as e:
                results["services"][name] = {
                    "status": "error",
                    "error": str(e),
                    "healthy": False,
                }
                results["healthy"] = False
        return results

    async def _start_database(self) -> None:
        try:
            from bitget_agent.services.database.service import init_database_service
            self._db = init_database_service(self.settings)
            await self._db.create_tables()
            logger.info("Database service initialized (SQLite)")
        except Exception:
            logger.exception("Database initialization failed")
            raise

    async def _start_event(self) -> None:
        try:
            from bitget_agent.services.event.manager import init_event_manager
            self._event = await init_event_manager(
                self.settings,
                keep_history=self.settings.debug,
                max_history=1000,
            )
            logger.info("Event manager initialized")
        except Exception:
            logger.warning("Event manager initialization skipped", exc_info=True)

    async def _start_chat(self) -> None:
        try:
            from bitget_agent.services.chat.service import init_chat_service
            if self._db:
                self._chat = await init_chat_service(self.settings, self._db, None)
                logger.info("Chat service initialized")
        except Exception:
            logger.warning("Chat initialization skipped", exc_info=True)

    async def _start_canvas(self) -> None:
        try:
            from bitget_agent.services.canvas.service import init_canvas_service
            if self._db:
                self._canvas = await init_canvas_service(self.settings, self._db, self._chat)
                logger.info("Canvas service initialized")
        except Exception:
            logger.warning("Canvas initialization skipped", exc_info=True)

    async def _start_coding_projects(self) -> None:
        if not getattr(self.settings, "coding_projects", None):
            return
        if not self.settings.coding_projects.enabled:
            return
        try:
            from bitget_agent.services.coding_projects.manager import init_coding_projects_service
            if self._db is None:
                return
            self._coding_projects = await init_coding_projects_service(self.settings, self._db)
            logger.info("Coding-projects service initialized")
        except Exception:
            logger.warning("Coding-projects initialization skipped", exc_info=True)

    async def _start_variable(self) -> None:
        try:
            from bitget_agent.services.variable.service import init_variable_service
            if self._db:
                self._variable = await init_variable_service(self.settings, self._db, None)
                logger.info("Variable service initialized")
        except Exception:
            logger.warning("Variable initialization skipped", exc_info=True)

    async def _start_llm(self) -> None:
        try:
            from bitget_agent.llm.service import LLMService
            self._llm_service = LLMService.from_settings()
            self._llm = {"tasks": self._llm_service.list_tasks()}
            logger.info("LLMService initialised with %d provider(s)", len(self._llm_service.list_providers()))
        except Exception:
            logger.warning("LLMService initialisation skipped", exc_info=True)

    async def _start_rules(self) -> None:
        try:
            from pathlib import Path
            from bitget_agent.config.constants import RULES_DIR
            from bitget_agent.rules.engine import RuleEngine

            raw = (self.settings.rules_directory or "").strip()
            rules_path = Path(raw).expanduser().resolve() if raw else RULES_DIR
            engine = RuleEngine(llm_service=self._llm_service)
            count = await engine.safe_load_directory(rules_path)
            self._rule_engine = engine
            logger.info("RuleEngine initialised: %d rule set(s) from %s", count, rules_path)
        except Exception:
            logger.warning("RuleEngine initialisation skipped", exc_info=True)

    async def _start_workflow_service(self) -> None:
        if not self._db:
            return
        try:
            from bitget_agent.workflow.engine import WorkflowExecutor
            from bitget_agent.workflow.nodes import bootstrap as bootstrap_nodes
            from bitget_agent.workflow.registry import FlowWorkflowRegistry
            from bitget_agent.workflow.server.event_bus import InMemoryEventBus
            from bitget_agent.workflow.services import WorkflowService

            wf_settings = self.settings.workflow
            await bootstrap_nodes(
                custom_dirs=(
                    [wf_settings.custom_nodes_dir]
                    if wf_settings.custom_nodes_dir
                    else None
                )
            )

            event_bus = InMemoryEventBus()

            tool_registry = None
            tool_executor = None
            try:
                from bitget_agent.tools.executor import ToolExecutor
                from bitget_agent.tools.registry import get_registry as _get_tool_registry
                tool_registry = _get_tool_registry()
                tool_executor = ToolExecutor(registry=tool_registry, service_manager=self)
            except Exception:
                logger.warning("Tool registry/executor not available for workflow engine", exc_info=True)

            executor = WorkflowExecutor(
                tool_registry=tool_registry,
                tool_executor=tool_executor,
                llm_service=self._llm_service,
                review_service=None,
                workflow_registry=None,
                cache_mode=wf_settings.cache_mode,
                cache_provider=None,
            )

            async def _publish_to_event_bus(event: Any) -> None:
                try:
                    await event_bus.publish_event(event.prompt_id, event)
                except Exception:
                    logger.warning("Workflow event bus publish failed", exc_info=True)

            executor.register_progress_handler(_publish_to_event_bus)
            registry = FlowWorkflowRegistry(self._db)

            from bitget_agent.workflow.prompt_map import build_prompt_map
            prompt_map = build_prompt_map(None)

            self._workflow_service = WorkflowService(
                db=self._db,
                executor=executor,
                registry=registry,
                queue=None,
                prompt_map=prompt_map,
            )
            logger.info("WorkflowService initialized (async enqueue, no broker queue)")
        except Exception:
            logger.warning("WorkflowService initialization skipped", exc_info=True)

    async def _start_cron(self) -> None:
        try:
            from bitget_agent.cron import CronExecutor, CronHookManager, CronManager

            if self._db:
                from bitget_agent.cron.repository import DatabaseJobRepository
                repository = DatabaseJobRepository(self._db)
                await repository.initialize()
            else:
                from bitget_agent.cron import JsonJobRepository
                repository = JsonJobRepository("/tmp/BitgetAgent/cron_jobs.json", auto_save_interval=30.0)
                await repository.initialize()

            workflow_executor = None
            workflow_registry = None
            if self._workflow_service is not None:
                workflow_executor = self._workflow_service._executor
                workflow_registry = self._workflow_service._registry

            executor = CronExecutor(
                workflow_executor=workflow_executor,
                workflow_registry=workflow_registry,
                default_timeout_sec=3600,
                max_concurrent_executions=10,
            )
            hook_manager = CronHookManager()
            self._cron = CronManager(
                repository=repository,
                executor=executor,
                hook_manager=hook_manager,
                timezone="UTC",
                redis_client=None,
            )
            await self._cron.start()
            logger.info("Cron manager started")
        except Exception:
            logger.warning("Cron manager initialization skipped", exc_info=True)

    async def _start_task_manager(self) -> None:
        try:
            from bitget_agent.services.task_manager import init_task_manager
            manager = init_task_manager(self.settings)
            self._task_manager = manager
            try:
                from bitget_agent.tasks.registration import register_default_handlers
                registered = await register_default_handlers(self, manager)
                logger.info("TaskManager initialised with %d handler(s)", registered)
            except Exception:
                logger.warning("TaskManager handler registration skipped", exc_info=True)
        except Exception:
            logger.warning("TaskManager initialization skipped", exc_info=True)

    async def _start_file_processing(self) -> None:
        try:
            from bitget_agent.services.file_processing.service import FileProcessingService
            self._file_processing = FileProcessingService()
            logger.info("File processing service initialized")
        except Exception:
            logger.warning("File processing service initialization skipped", exc_info=True)

    # ------------------------------------------------------------------
    # MCP bridge — bitget-mcp-server subprocess
    # ------------------------------------------------------------------

    def _build_bitget_mcp_server(self) -> MCPServer:
        """Build the MCPServer config for the bitget-mcp-server bridge."""
        from bitget_agent.mcp.base import MCPServer, MCPTransport

        import os as _os
        import shutil as _shutil

        _npx = _shutil.which("npx") or _shutil.which("npx.cmd")
        if not _npx:
            _npx = "npx"  # fallback — will fail with clear error later

        trading = self.settings.trading
        _mcp_args: list[str] = ["-y", "bitget-mcp-server"]
        if trading.sandbox_mode:
            _mcp_args.append("--paper-trading")

        mcp_env: dict[str, str] = {}
        if trading.bitget_api_key:
            mcp_env["BITGET_API_KEY"] = trading.bitget_api_key
            mcp_env["BITGET_SECRET_KEY"] = trading.bitget_api_secret
            mcp_env["BITGET_PASSPHRASE"] = trading.bitget_password

        # Propagate HTTP proxy so Node.js can reach Bitget API.
        _proxy_set = False
        for _proxy_var in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY"):
            _pv = _os.environ.get(_proxy_var, "")
            if _pv:
                mcp_env[_proxy_var] = _pv
                _proxy_set = True

        if not _proxy_set and _os.name == "nt":
            try:
                import winreg as _winreg
                _key = _winreg.OpenKey(
                    _winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                )
                _proxy_server, _ = _winreg.QueryValueEx(_key, "ProxyServer")
                _proxy_enable, _ = _winreg.QueryValueEx(_key, "ProxyEnable")
                _winreg.CloseKey(_key)
                if _proxy_enable and _proxy_server:
                    _proxy_url = f"http://{_proxy_server}"
                    mcp_env["HTTPS_PROXY"] = _proxy_url
                    mcp_env["HTTP_PROXY"] = _proxy_url
            except Exception:
                pass

        return MCPServer(
            name="bitget",
            transport=MCPTransport.STDIO,
            command=_npx,
            args=_mcp_args,
            env=mcp_env,
            auto_connect=True,
            timeout_sec=60,
        )

    async def _start_mcp_bridge(self) -> None:
        """Launch bitget-mcp-server as a child process and connect via MCP.

        The TypeScript ``bitget-mcp-server`` exposes all bitget-core tools
        (account, spot, futures, …) over stdio JSON-RPC.  This bridge
        auto-registers every tool as an ``mcp__bitget__<name>`` proxy in
        the global ToolRegistry so LLM agents can invoke them directly.

        Uses the **global singleton** ``get_mcp_manager()`` so the MCP API
        (``/api/v1/mcp/*``) and the frontend MCP page can also see and
        manage the bitget connection.
        """
        try:
            from bitget_agent.mcp.manager import get_mcp_manager

            trading = self.settings.trading
            self._mcp_manager = get_mcp_manager()  # global singleton

            # Always register the bitget server in the manager so it appears
            # in the MCP UI / API — even before credentials are set.
            if "bitget" not in self._mcp_manager.server_names:
                self._mcp_manager.add_server(self._build_bitget_mcp_server())
                logger.info("MCP bitget server registered in manager")

            if not trading.bitget_api_key or not trading.bitget_api_secret:
                logger.info(
                    "MCP bridge skipped — Bitget API credentials not configured"
                )
                return

            # --- connect ------------------------------------------------------
            connected = await self._mcp_manager.connect_server("bitget")
            if not connected:
                logger.warning("MCP bridge failed to connect to bitget-mcp-server")
                return

            # Register all bitget-core tools into the global ToolRegistry
            # so LLM agents see mcp__bitget__get_account_assets etc.
            try:
                count = await self._mcp_manager.register_tools_in_registry()
                logger.info(
                    "MCP bridge started — bitget-mcp-server connected, %d tools registered",
                    count,
                )
            except Exception:
                logger.warning(
                    "MCP bridge connected but tool registration failed",
                    exc_info=True,
                )

        except FileNotFoundError:
            logger.warning(
                "MCP bridge skipped — npx/bitget-mcp-server not found on PATH"
            )
        except Exception:
            logger.warning("MCP bridge startup failed", exc_info=True)

    async def _stop_mcp_bridge(self) -> None:
        """Disconnect and tear down the bitget-mcp-server subprocess."""
        if self._mcp_manager is None:
            return
        try:
            await self._mcp_manager.disconnect_all()
            logger.info("MCP bridge stopped")
        except Exception:
            logger.warning("MCP bridge shutdown error", exc_info=True)

    async def _start_session_manager(self) -> None:
        try:
            from bitget_agent.services.session.manager import SessionManager
            if self._db is None:
                return
            self._session_manager = SessionManager(self.settings, cache=None, database=self._db)
            logger.info("SessionManager initialised (SQLite-only)")
        except Exception:
            logger.warning("SessionManager initialisation skipped", exc_info=True)

    async def _start_agent_memory(self) -> None:
        if self._db is None:
            return
        try:
            from bitget_agent.memory.agent_memory import AgentMemory
            from bitget_agent.memory.embeddings import (
                LLMServiceEmbeddingProvider,
                NullEmbeddingProvider,
            )
            from bitget_agent.memory.episodic import EpisodicStore
            from bitget_agent.memory.procedural import ProceduralStore
            from bitget_agent.memory.semantic import SemanticStore

            embedding_dim = int(getattr(self.settings.llm, "embedding_dim", 1024) or 1024)

            if self._llm_service is not None:
                embeddings = LLMServiceEmbeddingProvider(
                    self._llm_service,
                    redis=None,
                    model=getattr(self.settings.llm, "embedding_model", None),
                    dimension=embedding_dim,
                )
            else:
                embeddings = NullEmbeddingProvider(dimension=embedding_dim)

            from bitget_agent.memory.vector import MilvusConnectionConfig
            vector_connection = MilvusConnectionConfig(enabled=False)

            episodic = EpisodicStore(
                database=self._db,
                embeddings=embeddings,
                vector_connection=vector_connection,
            )
            semantic = SemanticStore(
                database=self._db,
                embeddings=embeddings,
                vector_connection=vector_connection,
            )
            procedural = ProceduralStore(
                database=self._db,
                embeddings=embeddings,
                vector_connection=vector_connection,
            )
            self._agent_memory = AgentMemory(
                episodic=episodic,
                semantic=semantic,
                procedural=procedural,
                embeddings=embeddings,
            )
            logger.info("AgentMemory initialised (embedding_dim=%d, vector=off)", embedding_dim)
        except Exception:
            logger.warning("AgentMemory initialisation skipped", exc_info=True)


_service_manager: ServiceManager | None = None


def get_service_manager() -> ServiceManager:
    from bitget_agent.main import get_service_manager as _main_get_service_manager
    try:
        return _main_get_service_manager()
    except AssertionError:
        if _service_manager is None:
            raise RuntimeError("ServiceManager not initialized") from None
        return _service_manager


def init_service_manager(settings: "Settings") -> ServiceManager:
    global _service_manager
    _service_manager = ServiceManager(settings)
    return _service_manager
