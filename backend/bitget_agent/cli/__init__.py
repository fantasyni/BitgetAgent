"""BitgetAgent CLI package.

Command groups:

**Local-first (no server process)** — ``chat`` / bare ``BitgetAgent`` (interactive
``QueryEngine``-backed turns via :class:`~bitget_agent.agent.controller.AgentController`),
``init`` (``~/.BitgetAgent``), ``rules``, ``skills``, ``models`` (``providers.yaml``),
``config`` (per-repo ``.BitgetAgent/``), ``channels`` (runtime YAML), ``env``, ``clean``,
``prune``, ``doctor``, Alembic helpers (``migrate``, ``upgrade``, ``downgrade``).

**ASGI process** — ``run``, ``serve``, ``app`` (Uvicorn / Gunicorn for ``BitgetAgent.main:app``).

**HTTP API clients** — ``workflows``, ``tasks``, ``chats``, ``cron``, ``templates``,
``webhooks`` (``BITGETAGENT_API_URL``, optional ``BITGETAGENT_API_KEY``).

**Background** — ``daemon`` (PID file under ``BITGETAGENT_HOME``).

**Utilities** — ``execute`` (workflow run shortcut), ``shell`` (IPython / stdlib),
``version``, one-shot ``-m``.
"""

from bitget_agent.cli.http import CLIHttpClient, CLIHttpError, get_client
from bitget_agent.cli.main import cli, main
from bitget_agent.cli.utils import (
    console,
    create_table,
    format_bytes,
    format_duration,
    print_error,
    print_info,
    print_success,
    print_warning,
    prompt_confirm,
    prompt_text,
    status_badge,
)

__all__ = [
    "cli",
    "main",
    "console",
    "create_table",
    "format_bytes",
    "format_duration",
    "print_error",
    "print_info",
    "print_success",
    "print_warning",
    "prompt_confirm",
    "prompt_text",
    "status_badge",
    "CLIHttpClient",
    "CLIHttpError",
    "get_client",
]
