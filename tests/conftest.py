import os
from pathlib import Path

from dotenv import load_dotenv

# Load test environment before importing the Atlas application.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env.test", override=True)

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from atlas.db.session import get_db
from atlas.main import app


@pytest.fixture
def client():
    """Synchronous client for tests that don't access the database."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def sample_document():
    return {
        "filename": "boiler_manual.pdf",
        "file_type": "pdf",
    }


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    database_url = os.getenv("ATLAS_TEST_DATABASE_URL")

    if not database_url:
        raise RuntimeError("ATLAS_TEST_DATABASE_URL must point to an isolated test database.")

    # Safety check: never allow integration tests to use another database.
    url = make_url(database_url)

    if url.database != "atlas_test":
        raise RuntimeError(f"Tests must use atlas_test, but configured database is {url.database}")

    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        try:
            session_factory = async_sessionmaker(
                bind=connection,
                class_=AsyncSession,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )

            async with session_factory() as session:
                yield session

        finally:
            if transaction.is_active:
                await transaction.rollback()


@pytest_asyncio.fixture
async def api_client(db_session):
    """Async API client using the isolated test database session."""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_db, None)
