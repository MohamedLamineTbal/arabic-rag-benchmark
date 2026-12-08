.PHONY: install install-dense test test-all lint typecheck check hooks format

install:
	uv sync

install-dense:
	uv sync --extra dense

format:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest -m "not slow"

test-all:
	uv run pytest

check: lint typecheck test

hooks:
	uv run pre-commit install
