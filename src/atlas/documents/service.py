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
                file_type=file_type,
            )

            document = await self.repository.create(session, document)

            first_version = DocumentVersion(
                document_id=document.id,
                version_number=1,
                checksum=checksum,
                storage_path=storage_path,
            )

            session.add(first_version)
            await session.flush()

        return document

    async def get_document(
        self,
        session: AsyncSession,
        document_id: uuid.UUID,
    ) -> Document | None:
        return await self.repository.get_by_id(session, document_id)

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
