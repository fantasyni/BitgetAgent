"""Skills tools — progressive disclosure of Agent Skills to the model.

Shared configuration and helpers for the skills tool modules live here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bitget_agent.tools.skills.install import InstallSkillTool
from bitget_agent.tools.skills.loader import SkillTool
from bitget_agent.tools.skills.package_skill import PackageSkillTool
from bitget_agent.tools.skills.resource import SkillResourceTool, _read_resource_payload
from bitget_agent.tools.skills.script import SkillScriptTool

__all__ = [
    "InstallSkillTool",
    "PackageSkillTool",
    "SkillTool",
    "SkillResourceTool",
    "SkillScriptTool",
    "SkillsConfig",
    "_read_resource_payload",
    "resolve_skills_manager",
]


@dataclass(frozen=True)
class SkillsConfig:
    """Centralised limits for all skill tools."""

    max_content_chars: int = 200_000
    max_output_chars: int = 200_000
    default_script_timeout_s: int = 60
    max_script_timeout_s: int = 600
    # Same key as ``Settings.skill_scripts_enabled`` (see env prefix BitgetAgent_).
    env_flag: str = "BITGETAGENT_SKILL_SCRIPTS_ENABLED"


SKILLS_CONFIG = SkillsConfig()


async def resolve_skills_manager() -> Any | None:
    """Lazy-load the skills manager, ensuring skills are populated."""
    from bitget_agent.skills.manager import get_skills_manager

    manager = get_skills_manager()
    if manager is None:
        return None
    if not manager.all_skills:
        await manager.load_all()
    return manager
