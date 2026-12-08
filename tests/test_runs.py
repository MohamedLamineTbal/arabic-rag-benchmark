import json
import random
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from arag.runs import create_run_dir, git_state, make_run_id, package_versions, seed_everything


def test_make_run_id_is_sortable() -> None:
    assert make_run_id("default", datetime(2026, 12, 8, 14, 5, 1)) == "20261208-140501_default"


def test_create_run_dir_writes_provenance(tmp_path: Path) -> None:
    run_dir = create_run_dir(tmp_path, "r1", seed=7, command="test")
    info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert info["run_id"] == "r1"
    assert info["seed"] == 7
    assert set(info["git"]) == {"commit", "dirty"}
    assert "numpy" in info["packages"]


def test_create_run_dir_never_overwrites(tmp_path: Path) -> None:
    create_run_dir(tmp_path, "r1", seed=1, command="test")
    with pytest.raises(FileExistsError, match="never overwritten"):
        create_run_dir(tmp_path, "r1", seed=1, command="test")


def test_git_state_outside_a_checkout(tmp_path: Path) -> None:
    state = git_state(tmp_path)
    assert state.commit is None
    assert state.dirty is None


def test_seed_everything_is_repeatable() -> None:
    seed_everything(3)
    first = (random.random(), np.random.rand())
    seed_everything(3)
    assert (random.random(), np.random.rand()) == first


def test_package_versions_reports_missing_as_none() -> None:
    assert package_versions(("not-a-real-package-xyz",)) == {"not-a-real-package-xyz": None}
