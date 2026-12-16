.PHONY: test test-unit test-api coverage lint format-check check

test:
	uv run pytest -v

test-unit:
	uv run pytest -m unit -v

test-api:
	uv run pytest -m api -v

coverage:
	uv run pytest --cov=atlas --cov-report=term-missing

lint:
	uv run ruff check .

format-check:
	uv run ruff format --check .

check: lint format-check test

test-integration:
	set -a && . ./.env.test && set +a && \
	uv run alembic upgrade head && \
	uv run pytest tests/integration -v