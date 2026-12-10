"""Stop hook: run `make check` before Claude hands work back, when code changed.

Skipped when only docs changed. Exit code 2 sends the failure back to Claude to fix.
Runs once per stop: when Claude is already continuing because of this hook, it passes.
"""

import json
import subprocess
import sys

WATCHED = ["src", "tests", "configs", "pyproject.toml", ".claude/hooks"]
TAIL_LINES = 40


def main() -> int:
    """Run the checks if code changed; return the hook exit code."""
    event = json.load(sys.stdin)
    if event.get("stop_hook_active"):
        return 0
    changed = subprocess.run(
        ["git", "status", "--porcelain", "--", *WATCHED],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if not changed:
        return 0
    result = subprocess.run(["make", "check"], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        tail = "\n".join((result.stdout + result.stderr).splitlines()[-TAIL_LINES:])
        sys.stderr.write(f"`make check` failed; fix it before finishing:\n{tail}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
