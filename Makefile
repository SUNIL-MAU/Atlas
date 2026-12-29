.PHONY:dev test db-check test-unit test-api coverage lint format-check check db-check-test migrate-dev migrate-test current-dev current-test

dev:
	ATLAS_ENV=dev uv run uvicorn atlas.main:app --reload

test:
	uv run pytest -v

# Check development database connection
db-check:
	ATLAS_ENV=dev uv run python scripts/check_db.py

# Check test database connection
db-check-test:
	ATLAS_ENV=test uv run python scripts/check_db.py

migrate-dev:
	ATLAS_ENV=dev uv run alembic upgrade head

# Apply migrations to test database
migrate-test:
	ATLAS_ENV=test uv run alembic upgrade head

current-dev:
	ATLAS_ENV=dev uv run alembic current

# Check test migration revision
current-test:
	ATLAS_ENV=test uv run alembic current		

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

test-integration:
	set -a && . ./.env.test && set +a && \
	uv run alembic upgrade head && \
	uv run pytest tests/integration -v

check: test test-unit test-api lint format-check test coverage test-integration
