import os

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from atlas.main import app


@pytest.fixture
def client():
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

    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )

    yield engine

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
