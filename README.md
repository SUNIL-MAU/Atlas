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