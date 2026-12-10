"""Tests for the Claude Code PreToolUse guard in .claude/hooks/guard.py."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / ".claude" / "hooks" / "guard.py"


def load_guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location("guard", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()


def edit(path: str) -> dict[str, object]:
    return {"tool_name": "Edit", "tool_input": {"file_path": path}}


def bash(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


@pytest.mark.parametrize(
    "path",
    [
        "data/raw/labor_regulations_ar.pdf",
        "data/qrels/questions.jsonl",
        "data/qrels/failure_causes.jsonl",
        "data/qrels/judge_labels.jsonl",
        "results/20261208-101500_default/metrics.json",
        str(ROOT / "data/qrels/questions.jsonl"),
        ".env",
        "configs/.env.local",
        "keys/server.pem",
    ],
)
def test_protected_paths_are_blocked(path: str) -> None:
    assert guard.check(edit(path), ROOT) is not None


@pytest.mark.parametrize(
    "path",
    ["src/arag/config.py", "data/raw/SOURCES.md", "data/qrels/README.md", "docs/results.md"],
)
def test_other_paths_are_allowed(path: str) -> None:
    assert guard.check(edit(path), ROOT) is None


@pytest.mark.parametrize(
    "command",
    [
        "git push origin main",
        "git push --force origin feat/x",
        "git push -f origin feat/x",
        "git commit --no-verify -m 'x'",
        "git commit -m 'feat: x' -m 'Co-Authored-By: Claude <noreply@anthropic.com>'",
        "git commit -m 'Generated with Claude Code'",
        "rm -rf data/raw",
        "rm -rf results/",
        "echo '{}' >> data/qrels/questions.jsonl",
        "sed -i 's/a/b/' data/qrels/questions.jsonl",
        "echo '{}' >> data/qrels/judge_labels.jsonl",
        "mv results/a results/b",
    ],
)
def test_dangerous_commands_are_blocked(command: str) -> None:
    assert guard.check(bash(command), ROOT) is not None


@pytest.mark.parametrize(
    "command",
    [
        "git push -u origin feat/rerank",
        "git commit -m 'feat(eval): add compare'",
        "ls results/ 2>&1",
        "cat data/qrels/questions.jsonl | wc -l",
        "uv run arag evaluate -c configs/default.yaml --name default",
        "rm -rf data/processed/cache",
        "make check > /tmp/check.log 2>&1",
    ],
)
def test_ordinary_commands_are_allowed(command: str) -> None:
    assert guard.check(bash(command), ROOT) is None


def test_hook_exit_codes() -> None:
    def run(event: dict[str, object]) -> int:
        return subprocess.run(
            [sys.executable, str(GUARD)], input=json.dumps(event), text=True, check=False
        ).returncode

    assert run(edit("data/raw/x.pdf")) == 2
    assert run(edit("src/arag/cli.py")) == 0
    assert run({"tool_name": "Read", "tool_input": {"file_path": "data/raw/x.pdf"}}) == 0
