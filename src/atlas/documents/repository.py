import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from atlas.db.models import Document


class DocumentRepository:
    async def create(
        self,
        session: AsyncSession,
        document: Document,
    ) -> Document:
        session.add(document)
        await session.flush()
        return document

    async def get_by_id(
        self,
        session: AsyncSession,
        document_id: uuid.UUID,
    ) -> Document | None:
        statement = (
            select(Document)
            .options(selectinload(Document.versions))
            .where(Document.id == document_id)
        )

        result = await session.execute(statement)
        return result.scalar_one_or_none()

    async def count_documents(
        self,
        session: AsyncSession,
    ) -> int:
        statement = select(func.count()).select_from(Document)
        result = await session.scalar(statement)
        return result or 0

    async def list_documents(
        self,
        session: AsyncSession,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Document]:
        statement = (
            select(Document)
            .options(selectinload(Document.versions))
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )

        result = await session.scalars(statement)
        return list(result.all())
