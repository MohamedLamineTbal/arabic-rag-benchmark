"""Versioned prompt files: the exact words sent to the model live in `prompts/`, not in code.

A prompt file is YAML with a `version` and named templates. Templates use Python
`str.format` fields; the fields each template must contain are checked on loading,
so a typo fails before any model call.
"""

import string
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


def template_fields(template: str) -> set[str]:
    """Return the `{field}` names used in a format template."""
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class PromptFile(BaseModel):
    """A versioned prompt: system text, templates and per-language wording."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str = Field(pattern=r"^[a-z0-9_.-]+$")
    system: str = Field(min_length=1)
    templates: dict[str, str]
    languages: dict[str, str] = Field(default_factory=dict)  # lang code -> language name
    messages: dict[str, dict[str, str]] = Field(default_factory=dict)  # name -> lang -> text

    def check_fields(self, required: dict[str, set[str]]) -> Self:
        """Return self when every named template uses exactly the required fields.

        Raises:
            ValueError: when a template is missing or its fields differ.
        """
        problems = []
        for name, fields in required.items():
            if name not in self.templates:
                problems.append(f"template {name!r} is missing")
                continue
            found = template_fields(self.templates[name])
            if found != fields:
                problems.append(
                    f"template {name!r} uses {sorted(found)}, expected {sorted(fields)}"
                )
        if problems:
            raise ValueError(f"prompt {self.version}: " + "; ".join(problems))
        return self

    @model_validator(mode="after")
    def _messages_cover_languages(self) -> Self:
        for name, by_lang in self.messages.items():
            missing = [lang for lang in self.languages if lang not in by_lang]
            if missing:
                raise ValueError(f"message {name!r} has no text for {missing}")
        return self


def load_prompt(path: Path) -> PromptFile:
    """Load a prompt file.

    Raises:
        FileNotFoundError: when the file does not exist.
        ValueError: when it is not a valid prompt file.
    """
    with path.open(encoding="utf-8") as f:
        return PromptFile.model_validate(yaml.safe_load(f))
