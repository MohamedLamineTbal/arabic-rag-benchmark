"""The CI workflow parses and has the jobs the project relies on."""

from typing import Any

import yaml

from tests.conftest import PROJECT_ROOT

WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"


def _workflow() -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return data


def test_workflow_jobs() -> None:
    jobs = _workflow()["jobs"]
    assert set(jobs) == {"check", "api", "web", "images", "slow"}
    for job in jobs.values():
        assert job["runs-on"] and job["steps"]


def test_api_job_installs_the_extra_and_runs_its_tests() -> None:
    steps = " ".join(step.get("run", "") for step in _workflow()["jobs"]["api"]["steps"])
    assert "--extra api" in steps and "mypy" in steps and "tests/api" in steps


def test_web_job_lints_types_tests_and_builds_the_app() -> None:
    job = _workflow()["jobs"]["web"]
    assert job["defaults"]["run"]["working-directory"] == "web"
    steps = " ".join(step.get("run", "") for step in job["steps"])
    for command in ("npm ci", "npm run lint", "npm run typecheck", "npm test", "npm run build"):
        assert command in steps


def test_images_job_builds_what_compose_runs() -> None:
    steps = " ".join(step.get("run", "") for step in _workflow()["jobs"]["images"]["steps"])
    assert "docker compose config" in steps and "docker compose build" in steps


def test_manual_trigger_only_takes_the_slow_input() -> None:
    on = _workflow()[True]  # YAML 1.1 reads the `on` key as True
    assert set(on["workflow_dispatch"]["inputs"]) == {"slow"}
