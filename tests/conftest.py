from pathlib import Path
from typing import Any

import pytest
import yaml

from arag.config import Config, load_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "default.yaml"
FIXTURES = Path(__file__).parent / "fixtures"


def default_config_dict() -> dict[str, Any]:
    """Return the default config as a plain dict, for tests to modify."""
    with DEFAULT_CONFIG.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return data


def write_config(folder: Path, data: dict[str, Any]) -> Path:
    """Write a config YAML inside a fake project at `folder` and return its path."""
    (folder / "pyproject.toml").touch()
    path = folder / "configs" / "test.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def tmp_config(tmp_path: Path) -> Config:
    """The default config with every path inside a temporary project folder."""
    return load_config(write_config(tmp_path, default_config_dict()))
