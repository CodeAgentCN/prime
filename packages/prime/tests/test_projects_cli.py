from typing import Any, Optional

from prime_cli.api.projects import Project
from prime_cli.main import app
from typer.testing import CliRunner

runner = CliRunner()

TEST_ENV = {
    "COLUMNS": "200",
    "LINES": "50",
    "PRIME_DISABLE_VERSION_CHECK": "1",
    "PRIME_API_KEY": "test-key",
}


def _project() -> Project:
    return Project.model_validate(
        {
            "id": "cmproject0000000000000001",
            "name": "Battleship Baseline",
            "slug": "battleship-baseline",
            "status": "ACTIVE",
            "userId": "cmuser000000000000000001",
            "teamId": None,
            "createdAt": "2026-05-20T12:00:00Z",
            "updatedAt": "2026-05-20T12:00:00Z",
        }
    )


def test_project_create_sets_active_context(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    class DummyProjectsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def create(
            self,
            name: str,
            slug: Optional[str] = None,
            description: Optional[str] = None,
            team_id: Optional[str] = None,
        ) -> Project:
            assert name == "Battleship Baseline"
            assert slug is None
            assert description is None
            assert team_id is None
            return _project()

    monkeypatch.setattr("prime_cli.commands.projects.ProjectsClient", DummyProjectsClient)

    result = runner.invoke(app, ["project", "create", "Battleship Baseline"], env=TEST_ENV)

    assert result.exit_code == 0, result.output
    context_path = tmp_path / ".prime" / "lab" / "context.json"
    assert context_path.exists()
    assert "cmproject0000000000000001" in context_path.read_text()


def test_project_current_reads_active_context(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    context_dir = tmp_path / ".prime" / "lab"
    context_dir.mkdir(parents=True)
    (context_dir / "context.json").write_text(
        '{"project_id":"cmproject0000000000000001","team_id":null,'
        '"base_url":"https://api.primeintellect.ai"}'
    )

    class DummyProjectsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def get(self, project_ref: str, team_id: Optional[str] = None) -> Project:
            assert project_ref == "cmproject0000000000000001"
            assert team_id is None
            return _project()

    monkeypatch.setattr("prime_cli.commands.projects.ProjectsClient", DummyProjectsClient)

    result = runner.invoke(app, ["project", "current"], env=TEST_ENV)

    assert result.exit_code == 0, result.output
    assert "Battleship Baseline" in result.output
    assert "battleship-baseline" in result.output


def test_project_show_uses_active_context(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    context_dir = tmp_path / ".prime" / "lab"
    context_dir.mkdir(parents=True)
    (context_dir / "context.json").write_text(
        '{"project_id":"cmproject0000000000000001","team_id":null,'
        '"base_url":"https://api.primeintellect.ai"}'
    )

    class DummyProjectsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def get(self, project_ref: str, team_id: Optional[str] = None) -> Project:
            assert project_ref == "cmproject0000000000000001"
            assert team_id is None
            return _project()

    monkeypatch.setattr("prime_cli.commands.projects.ProjectsClient", DummyProjectsClient)

    result = runner.invoke(app, ["project", "show"], env=TEST_ENV)

    assert result.exit_code == 0, result.output
    assert "Battleship Baseline" in result.output
    assert "Not set" in result.output


def test_project_update_description(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    class DummyProjectsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def update(
            self,
            project_ref: str,
            name: Optional[str] = None,
            slug: Optional[str] = None,
            description: Optional[str] = None,
            team_id: Optional[str] = None,
        ) -> Project:
            assert project_ref == "battleship-baseline"
            assert name is None
            assert slug is None
            assert description == "Baseline and follow-up Battleship runs"
            assert team_id is None
            return _project().model_copy(
                update={"description": "Baseline and follow-up Battleship runs"}
            )

    monkeypatch.setattr("prime_cli.commands.projects.ProjectsClient", DummyProjectsClient)

    result = runner.invoke(
        app,
        [
            "project",
            "update",
            "battleship-baseline",
            "--description",
            "Baseline and follow-up Battleship runs",
        ],
        env=TEST_ENV,
    )

    assert result.exit_code == 0, result.output
    assert "Project updated" in result.output
    assert "Baseline and follow-up Battleship runs" in result.output


def test_project_update_requires_field(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))

    result = runner.invoke(app, ["project", "update", "battleship-baseline"], env=TEST_ENV)

    assert result.exit_code == 1
    assert "Provide --name, --slug, --description, or --clear-description" in result.output


def test_project_assign_run_uses_active_project(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    context_dir = tmp_path / ".prime" / "lab"
    context_dir.mkdir(parents=True)
    (context_dir / "context.json").write_text(
        '{"project_id":"cmproject0000000000000001","team_id":null,'
        '"base_url":"https://api.primeintellect.ai"}'
    )

    class DummyProjectsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def get(self, project_ref: str, team_id: Optional[str] = None) -> Project:
            assert project_ref == "cmproject0000000000000001"
            assert team_id is None
            return _project()

    class DummyRLClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def update_run_project(
            self,
            run_id: str,
            project_id: Optional[str],
            *,
            operation: str = "set",
            move_adapters: bool = True,
        ) -> tuple[object, int]:
            assert run_id == "run-123"
            assert project_id == "cmproject0000000000000001"
            assert operation == "add"
            assert move_adapters is True
            return object(), 2

    monkeypatch.setattr("prime_cli.commands.projects.ProjectsClient", DummyProjectsClient)
    monkeypatch.setattr("prime_cli.commands.projects.RLClient", DummyRLClient)

    result = runner.invoke(app, ["project", "assign", "run", "run-123"], env=TEST_ENV)

    assert result.exit_code == 0, result.output
    assert "Project assigned" in result.output
    assert "Adapters Updated" in result.output


def test_project_remove_eval_clears_project(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("prime_cli.main.check_for_update", lambda: (False, None))
    monkeypatch.setattr("prime_cli.commands.projects.APIClient", lambda: object())

    class DummyEvalsClient:
        def __init__(self, _api_client: Any) -> None:
            pass

        def update_evaluation(
            self,
            evaluation_id: str,
            *,
            clear_project: bool = False,
        ) -> dict:
            assert evaluation_id == "eval-123"
            assert clear_project is True
            return {"evaluation_id": evaluation_id}

    monkeypatch.setattr("prime_cli.commands.projects.EvalsClient", DummyEvalsClient)

    result = runner.invoke(app, ["project", "remove", "eval", "eval-123"], env=TEST_ENV)

    assert result.exit_code == 0, result.output
    assert "Project removed" in result.output
