"""Error messages the API sends: readable, and free of the server's own folders."""

import re
from pathlib import Path


def hide_local_paths(text: str, root: Path) -> str:
    """Show paths inside the project relative to it, and the home folder as `~`.

    Args:
        text: a message that may name files by absolute path.
        root: the project folder the configs resolve their paths against.

    Returns:
        The message, e.g. `data/qrels/questions.jsonl` for a file in the project.
    """
    text = re.sub(re.escape(str(root)) + r"(/|(?![\w.-]))", _relative, text)
    return re.sub(re.escape(str(Path.home())) + r"(?![\w.-])", "~", text)


def _relative(match: re.Match[str]) -> str:
    return "" if match.group(1) == "/" else "."


def failed_run_message(error: Exception, stage: str, root: Path) -> str:
    """Describe a failed evaluation for the Lab, without the server's folders.

    Args:
        error: what stopped the run.
        stage: `ingesting` or `evaluating`, where it stopped.
        root: the project folder.

    Returns:
        One sentence saying where the run stopped, then the error's own message.
    """
    detail = hide_local_paths(str(error), root) or type(error).__name__
    return f"The run stopped while {stage}. The server log has the full error.\n{detail}"
