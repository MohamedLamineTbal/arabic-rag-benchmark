from pathlib import Path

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
