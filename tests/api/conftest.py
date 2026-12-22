import pytest_asyncio
from httpx2 import ASGITransport, AsyncClient

from atlas.db.session import get_db
from atlas.main import app


@pytest_asyncio.fixture
async def api_client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        yield client

    app.dependency_overrides.pop(get_db, None)
