atlas/
├── src/
│   └── atlas/
│       ├── main.py
│       ├── config.py
│       ├── api/
│       ├── documents/
│       ├── knowledge/
│       └── ...
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   └── test_health.py
│   ├── integration/
│   ├── api/
│   ├── e2e/
│   └── fixtures/
│
├── evals/
│   ├── datasets/
│   └── experiments/
│
├── pyproject.toml
└── .github/
    └── workflows/
        └── ci.yml



uv run pytest -v     
uv run alembic init -t async migrations  
uv run alembic revision --autogenerate -m "create document tables" 

uv run uvicorn atlas.main:app --reload --app-dir src

git check-ignore -v .storage/test.txt

uv run python -c "from atlas.config import settings; print(settings.storage_dir, settings.max_upload_size_mb)"

Uploaded file
     |
     v
LocalStorage
     |
     +---- Create storage directory if missing
     |
     +---- Generate unique file path
     |
     +---- Write file in chunks
     |
     +---- Calculate SHA-256
     |
     +---- Return storage path and checksum



docker compose exec postgres psql -U atlas_user -d postgres


7. Useful commands to keep
You can run these directly from your Mac terminal without entering the PostgreSQL shell:

What you want	               Command
List databases	          docker compose exec postgres psql -U atlas_user -d postgres -c "\l"
List dev tables	     docker compose exec postgres psql -U atlas_user -d atlas_dev -c "\dt"
List test tables	     docker compose exec postgres psql -U atlas_user -d atlas_test -c "\dt"
View documents	          docker compose exec postgres psql -U atlas_user -d atlas_dev -c "SELECT * FROM documents;"
View document versions	docker compose exec postgres psql -U atlas_user -d atlas_dev -c "SELECT * FROM document_versions;"

docker compose exec postgres psql -U atlas_user -d atlas_test -c "SELECT                   
    id,
    document_version_id,
    status,
    parser_name,
    extracted_char_count,
    started_at,
    completed_at
FROM document_processing_jobs
ORDER BY created_at DESC;"


uv run ruff check src/atlas/db/models/

To generate migration:
ATLAS_ENV=dev uv run alembic revision --autogenerate -m "add processing job claim token"

To migrate updated schema:
ATLAS_ENV=dev uv run alembic upgrade head

To check the current migration:
ATLAS_ENV=dev uv run alembic current