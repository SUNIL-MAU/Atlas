import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.models import Document


class DocumentRepository:
    async def create(
        self,
        session: AsyncSession,
        document: Document,
    ) -> Document:
        session.add(document)
        await session.flush()
        await session.refresh(document)
        return document

    async def get_by_id(
        self,
        session: AsyncSession,
        document_id: uuid.UUID,
    ) -> Document | None:
        return await session.get(Document, document_id)

    async def list_documents(
        self,
        session: AsyncSession,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Document]:
        statement = (
            select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
        )

        result = await session.scalars(statement)
        return list(result.all())
