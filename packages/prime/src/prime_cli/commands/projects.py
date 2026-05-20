"""Lab Project commands."""

from typing import Optional

import typer
from prime_evals import EvalsAPIError, EvalsClient
from rich.table import Table

from prime_cli.api.deployments import DeploymentsClient
from prime_cli.api.projects import Project, ProjectsClient
from prime_cli.api.rl import RLClient
from prime_cli.core import Config

from ..client import APIClient, APIError
from ..utils import (
    PlainTyper,
    get_console,
    json_output_help,
    output_data_as_json,
    validate_output_format,
)
from ..utils.projects import (
    clear_project_context,
    get_active_project_id,
    read_project_context,
    write_project_context,
)

app = PlainTyper(help="Create and switch between Lab projects", no_args_is_help=True)
console = get_console()

PROJECT_JSON_HELP = json_output_help(
    ".project = {id, name, slug, description?, status, userId, teamId?, createdAt, updatedAt}",
)

PROJECT_LIST_JSON_HELP = json_output_help(
    ".projects[] = {id, name, slug, description?, status, userId, teamId?, createdAt, updatedAt}",
    ".total_count = number",
)


def _project_payload(project: Project) -> dict:
    return project.model_dump(mode="json", by_alias=True)


def _print_project(project: Project, *, active: bool = False) -> None:
    table = Table(title="Active Project" if active else "Project")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Name", project.name)
    table.add_row("Slug", project.slug)
    table.add_row("ID", project.id)
    table.add_row("Status", project.status)
    table.add_row("Team", project.team_id or "Personal")
    table.add_row("Description", project.description or "Not set")
    table.add_row("Created", project.created_at.isoformat())
    table.add_row("Updated", project.updated_at.isoformat())
    if project.archived_at:
        table.add_row("Archived", project.archived_at.isoformat())
    console.print(table)


def _active_project_ref_or_exit(config: Config) -> str:
    active_project_id = get_active_project_id(config)
    if not active_project_id:
        console.print("[yellow]No active project for this workspace.[/yellow]")
        raise typer.Exit(1)
    return active_project_id


def _normalize_artifact_kind(kind: str) -> str:
    normalized = kind.strip().lower().replace("_", "-")
    if normalized in {"run", "training", "training-run", "rft-run"}:
        return "training_run"
    if normalized in {"eval", "evaluation"}:
        return "evaluation"
    if normalized in {"adapter", "deployment", "inference", "lora"}:
        return "adapter"

    console.print("[red]Error:[/red] Kind must be one of run, eval, or adapter.")
    raise typer.Exit(1)


def _assignment_payload(
    *,
    kind: str,
    artifact_id: str,
    project_id: Optional[str],
    project_slug: Optional[str] = None,
    adapters_updated: Optional[int] = None,
) -> dict:
    payload = {
        "artifact_type": kind,
        "artifact_id": artifact_id,
        "project_id": project_id,
        "project_slug": project_slug,
    }
    if adapters_updated is not None:
        payload["adapters_updated"] = adapters_updated
    return payload


def _print_assignment_result(payload: dict, *, removed: bool = False) -> None:
    table = Table(title="Project Assignment")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Artifact Type", str(payload["artifact_type"]))
    table.add_row("Artifact ID", str(payload["artifact_id"]))
    table.add_row("Project", str(payload["project_slug"] or payload["project_id"] or "None"))
    if payload.get("adapters_updated") is not None:
        table.add_row("Adapters Updated", str(payload["adapters_updated"]))

    console.print(
        "[green]✓ Project removed[/green]" if removed else "[green]✓ Project assigned[/green]"
    )
    console.print(table)


@app.command("create", epilog=PROJECT_JSON_HELP)
def create_project(
    name: str = typer.Argument(..., help="Project display name"),
    slug: Optional[str] = typer.Option(None, "--slug", help="Stable project slug"),
    description: Optional[str] = typer.Option(
        None,
        "--description",
        "-d",
        help="Project description",
    ),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    use_project: bool = typer.Option(
        True,
        "--use/--no-use",
        help="Set the created project as the active project for this workspace.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Create a Lab project."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id

    try:
        project = ProjectsClient(APIClient()).create(
            name=name,
            slug=slug,
            description=description,
            team_id=resolved_team_id,
        )
        if use_project:
            write_project_context(project, config)

        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return

        console.print("[green]✓ Project created[/green]")
        _print_project(project, active=use_project)
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("list", epilog=PROJECT_LIST_JSON_HELP)
def list_projects(
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    include_archived: bool = typer.Option(
        False,
        "--include-archived",
        help="Include archived projects.",
    ),
    limit: int = typer.Option(100, "--limit", help="Maximum number of projects to list"),
    offset: int = typer.Option(0, "--offset", help="Number of projects to skip"),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """List Lab projects for the current workspace."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id

    try:
        projects, total = ProjectsClient(APIClient()).list(
            team_id=resolved_team_id,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        if output == "json":
            output_data_as_json(
                {
                    "projects": [_project_payload(project) for project in projects],
                    "total_count": total,
                    "offset": offset,
                    "limit": limit,
                },
                console,
            )
            return

        active_project_id = get_active_project_id(config)
        table = Table(title=f"Projects (Total: {total})")
        table.add_column("", style="green", no_wrap=True)
        table.add_column("Name", style="blue")
        table.add_column("Slug", style="green")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Status", style="yellow")
        table.add_column("Updated", style="magenta")
        for project in projects:
            table.add_row(
                "*" if project.id == active_project_id else "",
                project.name,
                project.slug,
                project.id,
                project.status,
                project.updated_at.isoformat(),
            )
        console.print(table)
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("show", epilog=PROJECT_JSON_HELP)
def show_project(
    project_ref: Optional[str] = typer.Argument(
        None,
        help="Project ID or slug. Defaults to the active project for this workspace.",
    ),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Show a Lab project and its configured fields."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id
    resolved_project_ref = project_ref or _active_project_ref_or_exit(config)

    try:
        project = ProjectsClient(APIClient()).get(
            resolved_project_ref,
            team_id=resolved_team_id,
        )

        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return

        _print_project(project, active=project.id == get_active_project_id(config))
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("use", epilog=PROJECT_JSON_HELP)
def use_project(
    project_ref: str = typer.Argument(..., help="Project ID or slug"),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Set the active Lab project for this workspace."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id

    try:
        project = ProjectsClient(APIClient()).get(project_ref, team_id=resolved_team_id)
        write_project_context(project, config)

        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return

        console.print("[green]✓ Active project updated[/green]")
        _print_project(project, active=True)
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("current", epilog=PROJECT_JSON_HELP)
def current_project(
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Show the active Lab project for this workspace."""
    validate_output_format(output, console)
    config = Config()
    active_project_id = get_active_project_id(config)
    context = read_project_context()

    if not active_project_id:
        if output == "json":
            output_data_as_json({"project": None}, console)
            return
        console.print("[yellow]No active project for this workspace.[/yellow]")
        return

    try:
        project = ProjectsClient(APIClient()).get(active_project_id, team_id=config.team_id)
        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return
        _print_project(project, active=True)
    except APIError:
        if output == "json":
            output_data_as_json({"project": context or {"project_id": active_project_id}}, console)
            return
        console.print(f"[yellow]Active project:[/yellow] {active_project_id}")
        if context.get("project_slug"):
            console.print(f"[dim]Slug:[/dim] {context['project_slug']}")
        console.print("[dim]Could not fetch current project details from the API.[/dim]")


@app.command("update", epilog=PROJECT_JSON_HELP)
def update_project(
    project_ref: Optional[str] = typer.Argument(
        None,
        help="Project ID or slug. Defaults to the active project for this workspace.",
    ),
    name: Optional[str] = typer.Option(None, "--name", help="Project display name"),
    slug: Optional[str] = typer.Option(None, "--slug", help="Stable project slug"),
    description: Optional[str] = typer.Option(
        None,
        "--description",
        "-d",
        help="Project description",
    ),
    clear_description: bool = typer.Option(
        False,
        "--clear-description",
        help="Clear the project description.",
    ),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Update a Lab project's user-editable fields."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id
    resolved_project_ref = project_ref or _active_project_ref_or_exit(config)

    if description is not None and clear_description:
        console.print(
            "[red]Error:[/red] Use either --description or --clear-description, not both."
        )
        raise typer.Exit(1)

    resolved_description = "" if clear_description else description

    if name is None and slug is None and resolved_description is None:
        console.print(
            "[red]Error:[/red] Provide --name, --slug, --description, or --clear-description."
        )
        raise typer.Exit(1)

    try:
        project = ProjectsClient(APIClient()).update(
            resolved_project_ref,
            name=name,
            slug=slug,
            description=resolved_description,
            team_id=resolved_team_id,
        )

        if get_active_project_id(config) == project.id:
            write_project_context(project, config)

        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return

        console.print("[green]✓ Project updated[/green]")
        _print_project(project, active=project.id == get_active_project_id(config))
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("clear")
def clear_project() -> None:
    """Clear the active Lab project for this workspace."""
    if clear_project_context():
        console.print("[green]✓ Active project cleared[/green]")
    else:
        console.print("[yellow]No active project was set.[/yellow]")


@app.command("assign")
def assign_artifact_to_project(
    kind: str = typer.Argument(..., help="Artifact kind: run, eval, or adapter"),
    artifact_id: str = typer.Argument(..., help="Training run, evaluation, or adapter ID"),
    project_ref: Optional[str] = typer.Argument(
        None,
        help="Project ID or slug. Defaults to the active project for this workspace.",
    ),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    move_adapters: bool = typer.Option(
        True,
        "--move-adapters/--no-move-adapters",
        help="For training runs, also add adapters created by the run to the project.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Add a training run, evaluation, or adapter to a Lab project."""
    validate_output_format(output, console)
    config = Config()
    api_client = APIClient()
    resolved_team_id = team_id if team_id is not None else config.team_id
    resolved_project_ref = project_ref or _active_project_ref_or_exit(config)
    normalized_kind = _normalize_artifact_kind(kind)

    try:
        project = ProjectsClient(api_client).get(
            resolved_project_ref,
            team_id=resolved_team_id,
        )

        adapters_updated: Optional[int] = None
        if normalized_kind == "training_run":
            _, adapters_updated = RLClient(api_client).update_run_project(
                artifact_id,
                project.id,
                operation="add",
                move_adapters=move_adapters,
            )
        elif normalized_kind == "evaluation":
            EvalsClient(api_client).update_evaluation(
                artifact_id,
                project_id=project.id,
            )
        else:
            DeploymentsClient(api_client).update_adapter_project(
                artifact_id,
                project.id,
                operation="add",
            )

        payload = _assignment_payload(
            kind=normalized_kind,
            artifact_id=artifact_id,
            project_id=project.id,
            project_slug=project.slug,
            adapters_updated=adapters_updated,
        )
        if output == "json":
            output_data_as_json(payload, console)
            return

        _print_assignment_result(payload)
    except (APIError, EvalsAPIError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("remove")
def remove_artifact_from_project(
    kind: str = typer.Argument(..., help="Artifact kind: run, eval, or adapter"),
    artifact_id: str = typer.Argument(..., help="Training run, evaluation, or adapter ID"),
    project_ref: Optional[str] = typer.Argument(
        None,
        help="Project ID or slug to remove. Omit to remove all project memberships.",
    ),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    move_adapters: bool = typer.Option(
        True,
        "--move-adapters/--no-move-adapters",
        help="For training runs, also remove adapters created by the run from the project.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Remove a training run, evaluation, or adapter from a Lab project."""
    validate_output_format(output, console)
    config = Config()
    api_client = APIClient()
    resolved_team_id = team_id if team_id is not None else config.team_id
    normalized_kind = _normalize_artifact_kind(kind)

    try:
        project: Optional[Project] = None
        if project_ref:
            project = ProjectsClient(api_client).get(
                project_ref,
                team_id=resolved_team_id,
            )

        adapters_updated: Optional[int] = None
        if normalized_kind == "training_run":
            _, adapters_updated = RLClient(api_client).update_run_project(
                artifact_id,
                project.id if project else None,
                operation="remove" if project else "clear",
                move_adapters=move_adapters,
            )
        elif normalized_kind == "evaluation":
            EvalsClient(api_client).update_evaluation(
                artifact_id,
                clear_project=True,
            )
        else:
            DeploymentsClient(api_client).update_adapter_project(
                artifact_id,
                project.id if project else None,
                operation="remove" if project else "clear",
            )

        payload = _assignment_payload(
            kind=normalized_kind,
            artifact_id=artifact_id,
            project_id=project.id if project else None,
            project_slug=project.slug if project else None,
            adapters_updated=adapters_updated,
        )
        if output == "json":
            output_data_as_json(payload, console)
            return

        _print_assignment_result(payload, removed=True)
    except (APIError, EvalsAPIError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)


@app.command("archive", epilog=PROJECT_JSON_HELP)
def archive_project(
    project_ref: str = typer.Argument(..., help="Project ID or slug"),
    team_id: Optional[str] = typer.Option(
        None,
        "--team-id",
        help="Team ID. Defaults to the active CLI team, if any.",
    ),
    output: str = typer.Option("table", "--output", "-o", help="Output format: table or json"),
) -> None:
    """Archive a Lab project."""
    validate_output_format(output, console)
    config = Config()
    resolved_team_id = team_id if team_id is not None else config.team_id

    try:
        project = ProjectsClient(APIClient()).archive(project_ref, team_id=resolved_team_id)
        if get_active_project_id(config) == project.id:
            clear_project_context()

        if output == "json":
            output_data_as_json({"project": _project_payload(project)}, console)
            return

        console.print("[green]✓ Project archived[/green]")
        _print_project(project)
    except APIError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)
