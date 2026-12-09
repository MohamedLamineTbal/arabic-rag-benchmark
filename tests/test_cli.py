from pathlib import Path

import pytest
from typer.testing import CliRunner

from arag.cli import app
from tests.conftest import DEFAULT_CONFIG, default_config_dict, write_config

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
