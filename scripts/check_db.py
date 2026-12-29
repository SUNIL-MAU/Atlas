import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from atlas.config import settings


async def main() -> None:
    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
    )

    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT current_database(), current_user"))

            database_name, database_user = result.one()

            print(f"Connected database: {database_name}")
            print(f"Database user: {database_user}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
