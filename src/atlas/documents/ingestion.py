import logging
from pathlib import Path
from typing import BinaryIO

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from atlas.config import settings
from atlas.documents.service import DocumentService
from atlas.documents.validator import DocumentValidator
from atlas.storage.local import LocalStorage

logger = logging.getLogger(__name__)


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
            # 3. Register document, version and queued job
            #    in one database transaction.
            document = await self.document_service.create_document_with_processing_job(
                session=session,
                filename=Path(filename).name,
                file_type=extension.lstrip("."),
                checksum=stored_file.checksum,
                storage_path=stored_file.storage_path,
            )

            return document

        except Exception:
            # 4. Database operation failed. Remove the orphaned file.
            try:
                storage_root = Path(settings.storage_dir).resolve()
                file_path = (storage_root / stored_file.storage_path).resolve()

                # Never delete a path outside the storage directory.
                if file_path.is_relative_to(storage_root):
                    await run_in_threadpool(
                        file_path.unlink,
                        missing_ok=True,
                    )
                else:
                    logger.error(
                        "Refusing to delete file outside storage directory: %s",
                        file_path,
                    )

            except OSError:
                logger.exception(
                    "Failed to clean up uploaded file: %s",
                    stored_file.storage_path,
                )

            raise
