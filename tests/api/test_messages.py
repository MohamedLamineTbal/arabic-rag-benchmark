from pathlib import Path

import pytest

from arag.api.messages import failed_run_message, hide_local_paths

ROOT = Path("/srv/app")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("/srv/app/data/qrels/q.jsonl does not exist", "data/qrels/q.jsonl does not exist"),
        ("missing PDFs in /srv/app", "missing PDFs in ."),
        ("/srv/apple/x.pdf not found", "/srv/apple/x.pdf not found"),  # another folder
        ("see `arag ingest`", "see `arag ingest`"),
    ],
)
def test_hide_local_paths_inside_the_project(text: str, expected: str) -> None:
    assert hide_local_paths(text, ROOT) == expected


def test_hide_local_paths_outside_the_project_hides_the_home_folder() -> None:
    home = Path.home()
    assert hide_local_paths(f"{home}/models/x.bin missing", ROOT) == "~/models/x.bin missing"


def test_failed_run_message_says_where_the_run_stopped() -> None:
    error = FileNotFoundError("/srv/app/data/processed/passages.jsonl not found")
    assert failed_run_message(error, "ingesting", ROOT) == (
        "The run stopped while ingesting. The server log has the full error.\n"
        "data/processed/passages.jsonl not found"
    )


def test_failed_run_message_without_text_names_the_error() -> None:
    assert failed_run_message(KeyError(), "evaluating", ROOT).endswith("\nKeyError")
