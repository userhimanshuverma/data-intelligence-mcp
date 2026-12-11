.PHONY: install demo run test lint typecheck clean

install:
	uv sync --extra dev

demo:
	uv run python scripts/generate_sample_catalog.py

run:
	uv run python -m data_intelligence.main

test:
	uv run pytest -q

lint:
	uv run ruff check src tests scripts

typecheck:
	uv run mypy src

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache build dist
