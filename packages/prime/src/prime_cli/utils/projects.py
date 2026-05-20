"""Local active-project context for Lab workflows."""

import json
import os
from pathlib import Path
from typing import Optional

from prime_cli.api.projects import Project, ProjectsClient
from prime_cli.core import APIClient, Config

PROJECT_CONTEXT_ENV = "PRIME_PROJECT_ID"


def project_context_path(workspace: Optional[Path] = None) -> Path:
    root = (workspace or Path.cwd()).resolve()
    return root / ".prime" / "lab" / "context.json"


def read_project_context(workspace: Optional[Path] = None) -> dict:
    path = project_context_path(workspace)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_project_context(project: Project, config: Optional[Config] = None) -> None:
    config = config or Config()
    path = project_context_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "project_id": project.id,
                "project_slug": project.slug,
                "project_name": project.name,
                "team_id": project.team_id,
                "base_url": config.base_url,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def clear_project_context(workspace: Optional[Path] = None) -> bool:
    path = project_context_path(workspace)
    if not path.exists():
        return False
    path.unlink()
    return True


def get_active_project_id(config: Optional[Config] = None) -> Optional[str]:
    env_project_id = os.getenv(PROJECT_CONTEXT_ENV)
    if env_project_id and env_project_id.strip():
        return env_project_id.strip()

    config = config or Config()
    context = read_project_context()
    if not context:
        return None

    if context.get("base_url") and context.get("base_url") != config.base_url:
        return None
    if context.get("team_id") != config.team_id:
        return None

    project_id = context.get("project_id")
    return str(project_id) if project_id else None


def resolve_project_id(
    project_ref: Optional[str],
    *,
    no_project: bool = False,
    config: Optional[Config] = None,
    client: Optional[APIClient] = None,
) -> Optional[str]:
    if no_project:
        return None

    config = config or Config()
    if project_ref:
        projects_client = ProjectsClient(client or APIClient())
        return projects_client.get(project_ref, team_id=config.team_id).id

    return get_active_project_id(config)
