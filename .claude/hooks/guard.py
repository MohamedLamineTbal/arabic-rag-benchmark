"""PreToolUse guard: stop Claude Code from touching what the project rules protect.

Reads the hook event (JSON) on stdin. Exit code 2 blocks the tool call and shows the
reason to Claude; exit code 0 lets it run. Git hooks and CI enforce code quality; this
guard only covers what is specific to an agent working in the repository.
"""

import json
import os
import re
import sys
from pathlib import Path

PROTECTED = {
    "data/raw/": "data/raw is read-only: the original PDFs are never modified",
    "data/qrels/questions.jsonl": "questions and relevance labels are written by a person only",
    "data/qrels/failure_causes.jsonl": "confirmed failure causes are written by a person only",
    "data/qrels/judge_labels.jsonl": "human labels of judge decisions are written by a person only",
    "results/": "run folders are written by `arag evaluate` only and are never overwritten",
}
ALLOWED = {"data/raw/SOURCES.md"}
SECRET_NAME = re.compile(r"(^|/)(\.env(\..*)?|.*\.(pem|key)|credentials\.json)$")
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
WRITE_VERB = re.compile(r"\b(rm|mv|cp|tee|truncate|touch|sed\s+-i)\b")
PATH_IN_COMMAND = {
    prefix: re.compile(r"(^|[\s'\"=/])" + re.escape(prefix.rstrip("/")) + r"(/|\s|$|['\"])")
    for prefix in PROTECTED
}
ATTRIBUTION = re.compile(r"co-authored-by|generated with|claude\.ai/code", re.IGNORECASE)


def relative(path: str, root: Path) -> str:
    """Return `path` relative to the project root, with forward slashes."""
    p = Path(path)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(root.resolve())
        except ValueError:
            return p.as_posix()
    return p.as_posix().removeprefix("./")


def protected_reason(rel: str) -> str | None:
    """Return why a project-relative path must not be written, or None if it may be."""
    if rel in ALLOWED:
        return None
    for prefix, reason in PROTECTED.items():
        if rel == prefix.rstrip("/") or rel.startswith(prefix):
            return reason
    if SECRET_NAME.search(rel):
        return "secret files are never written by Claude"
    return None


def check_bash(command: str) -> str | None:
    """Return why a shell command must not run, or None if it may."""
    if re.search(r"\bgit\b.*\bpush\b", command):
        if re.search(r"(\s-f\b|--force)", command):
            return "force-pushing is not allowed"
        if re.search(r"\bpush\b.*\b(main|HEAD:main)\b", command):
            return "never push to main; push a branch and open a pull request"
    if re.search(r"\bgit\b.*--no-verify", command):
        return "git hooks must not be skipped"
    if re.search(r"\bgit\b.*\bcommit\b", command) and ATTRIBUTION.search(command):
        return "the repository owner is the only author: no AI attribution in commits"
    for prefix, reason in PROTECTED.items():
        pattern = PATH_IN_COMMAND[prefix]
        redirect = re.search(r">>?\s*['\"]?(\./)?" + re.escape(prefix.rstrip("/")), command)
        if redirect or (WRITE_VERB.search(command) and pattern.search(command)):
            return f"{reason} (the shell command would write to {prefix})"
    return None


def check(event: dict[str, object], root: Path) -> str | None:
    """Return why the tool call must be blocked, or None to allow it.

    Args:
        event: the PreToolUse hook event.
        root: the project root.
    """
    tool = event.get("tool_name")
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool in EDIT_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if isinstance(path, str):
            return protected_reason(relative(path, root))
    if tool == "Bash":
        command = tool_input.get("command")
        if isinstance(command, str):
            return check_bash(command)
    return None


def main() -> int:
    """Run the guard on the event from stdin and return the hook exit code."""
    event = json.load(sys.stdin)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd()))
    reason = check(event, root)
    if reason:
        sys.stderr.write(f"Blocked by project guard: {reason}.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
