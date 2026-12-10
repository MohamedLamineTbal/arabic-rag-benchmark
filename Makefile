.PHONY: install install-dense install-qdrant install-app install-llm install-api app serve test test-all lint typecheck check hooks format

install:
	uv sync

install-dense:
	uv sync --extra dense

install-llm:
	uv sync --extra llm

install-qdrant:
	uv sync --extra dense --extra qdrant

install-app:
	uv sync --extra dense --extra app

app:
	uv run arag app --config configs/default.yaml

install-api:
	uv sync --extra api

serve:
	uv run arag serve --config configs/default.yaml

format:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest -m "not slow" --cov

test-all:
	uv run pytest

check: lint typecheck test

hooks:
	uv run pre-commit install
