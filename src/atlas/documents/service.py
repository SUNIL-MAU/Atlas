import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.models import Document, DocumentVersion
from atlas.documents.repository import DocumentRepository


class DocumentService:
    def __init__(self) -> None:
        self.repository = DocumentRepository()

    async def create_document(
        self,
        session: AsyncSession,
        filename: str,
        file_type: str,
        checksum: str,
        storage_path: str,
    ) -> Document:

        async with session.begin():
            document = Document(
                filename=filename,
            )

            document = await self.repository.create(
                session,
                document,
            )

            version = DocumentVersion(
                document_id=document.id,
                file_type=file_type,
                version_number=1,
                checksum=checksum,
                storage_path=storage_path,
            )

            session.add(version)
            await session.flush()

            document_id = document.id

        # The write transaction has committed.
        # Reload the document with its versions eagerly loaded.
        result = await self.repository.get_by_id(
            session,
            document_id,
        )

        if result is None:
            raise RuntimeError("Created document could not be retrieved")

        return result

    async def get_document(
        self,
        session: AsyncSession,
        document_id: uuid.UUID,
    ) -> Document | None:
        return await self.repository.get_by_id(
            session,
            document_id,
        )

    async def list_documents(
        self,
        session: AsyncSession,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Document]:
        return await self.repository.list_documents(
            session,
            limit=limit,
            offset=offset,
        )

    async def count_documents(
        self,
        session: AsyncSession,
    ) -> int:
        return await self.repository.count_documents(session)
