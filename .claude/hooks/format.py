"""PostToolUse hook: format and lint a Python file right after Claude edits it.

Exit code 2 shows remaining lint errors to Claude so it fixes them straight away.
"""

import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Format and lint the edited file; return the hook exit code."""
    event = json.load(sys.stdin)
    tool_input = event.get("tool_input") or {}
    path = Path(str(tool_input.get("file_path", "")))
    if path.suffix != ".py" or not path.is_file():
        return 0
    subprocess.run(["uv", "run", "ruff", "format", "--quiet", str(path)], check=False)
    lint = subprocess.run(
        ["uv", "run", "ruff", "check", "--fix", "--quiet", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if lint.returncode != 0:
        sys.stderr.write(lint.stdout + lint.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
