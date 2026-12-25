from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from atlas.config import settings
from atlas.db.models.document import DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.db.repositories.extracted_block import ExtractedBlockRepository
from atlas.db.repositories.processing import ProcessingJobRepository
from atlas.documents.lifecycle import validate_transition
from atlas.documents.parsing import DocumentParser


class ProcessingService:
    def __init__(self) -> None:
        self.job_repository = ProcessingJobRepository()
        self.block_repository = ExtractedBlockRepository()
        self.parser = DocumentParser()

    def _resolve_file_path(self, storage_path: str) -> Path:
        storage_root = Path(settings.storage_dir).resolve()
        file_path = (storage_root / storage_path).resolve()

        if not file_path.is_relative_to(storage_root):
            raise ValueError("Invalid document storage path")

        if not file_path.is_file():
            raise FileNotFoundError(f"Original document not found: {storage_path}")

        return file_path

    async def _transition(
        self,
        session: AsyncSession,
        job: DocumentProcessingJob,
        new_status: str,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        validate_transition(job.status, new_status)

        now = datetime.now(UTC)

        job.status = new_status
        job.error_code = error_code
        job.error_message = error_message

        if new_status == "processing":
            job.started_at = now

        if new_status in {
            "succeeded",
            "succeeded_with_warnings",
            "needs_ocr",
            "failed",
            "cancelled",
            "timed_out",
        }:
            job.completed_at = now

        await session.flush()

    async def process_document(
        self,
        session: AsyncSession,
        document_version: DocumentVersion,
    ) -> DocumentProcessingJob:

        # Capture values before committing.
        storage_path = document_version.storage_path
        version_id = document_version.id

        # Transaction A: create and start one processing job.
        job = await self.job_repository.create(
            session=session,
            document_version_id=version_id,
            attempt_number=1,
        )

        job_id = job.id

        await self._transition(
            session=session,
            job=job,
            new_status="processing",
        )

        # Persist processing status before parsing.
        await session.commit()

        try:
            # Resolve the original file after job creation.
            file_path = self._resolve_file_path(storage_path)

            # Parsing is synchronous, so execute it in a threadpool.
            extracted_document = await run_in_threadpool(
                self.parser.parse,
                file_path,
            )

            extracted_text = extracted_document.full_text
            extracted_char_count = len(extracted_text)

            # Reload the job after the previous commit.
            job = await self.job_repository.get_by_id(
                session=session,
                job_id=job_id,
            )

            if job is None:
                raise RuntimeError("Processing job disappeared during execution")

            # Determine parser name from the actual file extension.
            file_type = file_path.suffix.lower().lstrip(".")
            job.parser_name = self._parser_name(file_type)

            # Empty extraction is not successful processing.
            if not extracted_text.strip():
                await self._transition(
                    session=session,
                    job=job,
                    new_status="needs_ocr",
                    error_code="NO_EXTRACTABLE_TEXT",
                    error_message=("The document contains no usable text. OCR may be required."),
                )

                await session.commit()
                return job

            # Transaction B: persist blocks and final status together.
            await self.block_repository.create_many(
                session=session,
                processing_job_id=job_id,
                extracted_document=extracted_document,
            )

            job.extracted_char_count = extracted_char_count

            await self._transition(
                session=session,
                job=job,
                new_status="succeeded",
            )

            # Both block persistence and succeeded status are committed
            # atomically.
            await session.commit()

            return job

        except Exception as exc:
            # Undo any incomplete block persistence or status update.
            await session.rollback()

            # Record failure in a new transaction.
            failed_job = await self.job_repository.get_by_id(
                session=session,
                job_id=job_id,
            )

            if failed_job is None:
                raise RuntimeError("Processing job disappeared during execution") from exc

            await self._transition(
                session=session,
                job=failed_job,
                new_status="failed",
                error_code=type(exc).__name__,
                error_message=str(exc)[:2000],
            )

            await session.commit()

            return failed_job

    @staticmethod
    def _parser_name(file_type: str) -> str:
        return {
            "pdf": "PyMuPDF",
            "docx": "python-docx",
            "txt": "UTF-8",
        }.get(file_type.lower(), "unknown")
