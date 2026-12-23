from pathlib import Path
from typing import BinaryIO

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from atlas.config import settings
from atlas.documents.service import DocumentService
from atlas.documents.validator import DocumentValidator
from atlas.storage.local import LocalStorage


class DocumentIngestionService:
    def __init__(self) -> None:
        self.validator = DocumentValidator(max_size_bytes=settings.max_upload_size_mb * 1024 * 1024)

        self.storage = LocalStorage(settings.storage_dir)
        self.document_service = DocumentService()

    async def ingest(
        self,
        session: AsyncSession,
        source: BinaryIO,
        filename: str,
    ):
        # 1. Validate before saving anything.
        extension, _ = await run_in_threadpool(
            self.validator.validate,
            source,
            filename,
        )

        # 2. Save the original document.
        stored_file = await run_in_threadpool(
            self.storage.save,
            source,
            extension,
        )

        try:
            # 3. Register document and first version in PostgreSQL.
            document = await self.document_service.create_document(
                session=session,
                filename=Path(filename).name,
                file_type=extension.lstrip("."),
                checksum=stored_file.checksum,
                storage_path=stored_file.storage_path,
            )

            return document

        except Exception:
            # 4. Database operation failed. Remove orphaned file.
            run_in_threadpool(settings.storage_dir, stored_file.storage_path).unlink(
                missing_ok=True
            )
            raise
