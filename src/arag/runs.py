"""Run folders: one per run, never overwritten, with the provenance needed to reproduce it."""

import importlib.metadata
import importlib.util
import json
import logging
import os
import platform
import random
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

TRACKED_PACKAGES = (
    "numpy",
    "pymupdf",
    "rank-bm25",
    "sentence-transformers",
    "faiss-cpu",
    "torch",
    "pydantic",
)


@dataclass(frozen=True)
class GitState:
    commit: str | None
    dirty: bool | None


def git_state(folder: Path) -> GitState:
    """Return the commit and uncommitted-changes flag of the git checkout holding `folder`.

    Args:
        folder: any folder inside the checkout.

    Returns:
        The state, with None values when `folder` is not in a git checkout.
    """

    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", *args], cwd=folder, capture_output=True, text=True, check=True
            )
        except (OSError, subprocess.CalledProcessError):
            return None
        return out.stdout.strip()

    commit = git("rev-parse", "HEAD")
    if commit is None:
        return GitState(commit=None, dirty=None)
    status = git("status", "--porcelain", "--untracked-files=no")
    return GitState(commit=commit, dirty=bool(status) if status is not None else None)


def package_versions(names: tuple[str, ...] = TRACKED_PACKAGES) -> dict[str, str | None]:
    """Return installed versions of the given packages (None when not installed)."""
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def seed_everything(seed: int) -> None:
    """Seed Python, numpy and, when installed, torch.

    Args:
        seed: the config's seed.
    """
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    if importlib.util.find_spec("torch") is not None:
        import torch

        torch.manual_seed(seed)


def make_run_id(name: str, now: datetime) -> str:
    """Return a sortable run id such as `20261208-142501_default`."""
    return f"{now.strftime('%Y%m%d-%H%M%S')}_{name}"


def create_run_dir(results_dir: Path, run_id: str, seed: int, command: str) -> Path:
    """Create `results_dir/run_id` and write run.json with provenance.

    Args:
        results_dir: the folder holding all runs.
        run_id: the new run's id.
        seed: the seed used.
        command: a short description of what produced the run.

    Returns:
        The new run folder.

    Raises:
        FileExistsError: when the run folder already exists. Results are never overwritten.
    """
    state = git_state(Path(__file__).parent)
    run_dir = results_dir / run_id
    results_dir.mkdir(parents=True, exist_ok=True)
    try:
        run_dir.mkdir()
    except FileExistsError:
        raise FileExistsError(
            f"{run_dir} already exists; results are never overwritten, use a new run id"
        ) from None
    info = {
        "run_id": run_id,
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": command,
        "seed": seed,
        "git": asdict(state),
        "python": platform.python_version(),
        "packages": package_versions(),
    }
    (run_dir / "run.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    if state.dirty:
        logger.warning("Run %s uses uncommitted code changes", run_id)
    return run_dir
