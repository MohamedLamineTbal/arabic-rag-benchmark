from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from arag.cli import app
from arag.config import Config, load_config
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.conftest import DEFAULT_CONFIG, default_config_dict, write_config
from tests.retrievers.helpers import corpus

runner = CliRunner()


def test_check_config_accepts_default() -> None:
    result = runner.invoke(app, ["check-config", "--config", str(DEFAULT_CONFIG)])
    assert result.exit_code == 0
    assert "valid" in result.output


def test_check_config_reports_errors_without_traceback(tmp_path: Path) -> None:
    data = default_config_dict()
    data["seed"] = "not a number"
    path = write_config(tmp_path, data)
    result = runner.invoke(app, ["check-config", "--config", str(path)])
    assert result.exit_code == 2
    assert "Invalid config" in result.output


def test_serve_needs_api_section(tmp_path: Path) -> None:
    data = default_config_dict()
    del data["api"]
    result = runner.invoke(app, ["serve", "--config", str(write_config(tmp_path, data))])
    assert result.exit_code == 2
    assert "api" in result.output


def test_serve_needs_api_extra(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("arag.cli.importlib.util.find_spec", lambda name: None)
    path = write_config(tmp_path, default_config_dict())
    result = runner.invoke(app, ["serve", "--config", str(path)])
    assert result.exit_code == 1
    assert "install-api" in result.output


def test_serve_starts_uvicorn_with_config_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    uvicorn = pytest.importorskip("uvicorn")
    pytest.importorskip("fastapi")
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))
    path = write_config(tmp_path, default_config_dict())
    result = runner.invoke(app, ["serve", "--config", str(path), "--port", "8123"])
    assert result.exit_code == 0, result.output
    assert calls == [{"host": "127.0.0.1", "port": 8123}]
    result = runner.invoke(app, ["serve", "--config", str(path), "--host", "0.0.0.0"])
    assert result.exit_code == 0, result.output
    assert calls[1] == {"host": "0.0.0.0", "port": 8000}


def _project(tmp_path: Path) -> tuple[Config, list[str]]:
    """A temporary project with the default config; returns it and the --config args."""
    path = write_config(tmp_path, default_config_dict())
    return load_config(path), ["--config", str(path)]


def _with_passages(cfg: Config) -> None:
    write_passages(corpus(), passages_path(cfg))


def test_ingest_without_documents_fails_cleanly(tmp_path: Path) -> None:
    _, args = _project(tmp_path)
    result = runner.invoke(app, ["ingest", *args])
    assert result.exit_code == 1
    assert "Traceback" not in result.output


def test_commands_need_ingested_passages(tmp_path: Path) -> None:
    _, args = _project(tmp_path)
    result = runner.invoke(app, ["show", *args, "p1"])
    assert result.exit_code == 1
    assert "run `arag ingest` first" in result.output


def test_show_prints_a_passage_or_fails_for_an_unknown_id(tmp_path: Path) -> None:
    cfg, args = _project(tmp_path)
    _with_passages(cfg)
    result = runner.invoke(app, ["show", *args, "p3"])
    assert result.exit_code == 0
    assert "annual leave" in result.output
    unknown = runner.invoke(app, ["show", *args, "nope"])
    assert unknown.exit_code == 1
    assert "no passage 'nope'" in unknown.output


def test_search_rejects_an_unknown_system(tmp_path: Path) -> None:
    cfg, args = _project(tmp_path)
    _with_passages(cfg)
    result = runner.invoke(app, ["search", *args, "--system", "nope", "leave"])
    assert result.exit_code == 2
    assert "unknown system 'nope'" in result.output


def test_validate_questions_without_a_questions_file(tmp_path: Path) -> None:
    _, args = _project(tmp_path)
    result = runner.invoke(app, ["validate-questions", *args])
    assert result.exit_code == 1
    assert "does not exist yet" in result.output


def test_evaluate_without_questions_fails_cleanly(tmp_path: Path) -> None:
    cfg, args = _project(tmp_path)
    _with_passages(cfg)
    result = runner.invoke(app, ["evaluate", *args, "--name", "x"])
    assert result.exit_code == 1
    assert "Cannot evaluate" in result.output


def test_app_explains_the_missing_extra(tmp_path: Path) -> None:
    _, args = _project(tmp_path)
    with patch("importlib.util.find_spec", return_value=None):
        result = runner.invoke(app, ["app", *args])
    assert result.exit_code == 1
    assert "make install-app" in result.output
