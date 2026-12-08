"""Golden-file snapshots: fail when output changes, until the change is accepted on purpose.

Accept a change by re-running with UPDATE_SNAPSHOTS=1 and committing the new file;
the diff then shows exactly what changed, for review.
"""

import json
import os
from pathlib import Path

SNAPSHOTS = Path(__file__).parent / "snapshots"


def assert_snapshot(name: str, data: object) -> None:
    """Compare `data` with the stored snapshot `name`, or write it when updating.

    Args:
        name: file name inside tests/snapshots/.
        data: JSON-serializable value.
    """
    path = SNAPSHOTS / name
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1" or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if os.environ.get("CI"):
            raise AssertionError(f"snapshot {name} was missing; generate and commit it locally")
        return
    expected = path.read_text(encoding="utf-8")
    assert text == expected, (
        f"output differs from tests/snapshots/{name}. If the change is intended, run "
        "`UPDATE_SNAPSHOTS=1 uv run pytest tests/test_snapshots.py`, review the diff "
        "and explain it in the PR."
    )
