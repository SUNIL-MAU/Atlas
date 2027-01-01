import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from atlas.config import settings
from atlas.db.models.document import DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.db.repositories.extracted_block import ExtractedBlockRepository
from atlas.db.repositories.processing import ProcessingJobRepository
from atlas.documents.lifecycle import validate_transition
from atlas.documents.parsing import DocumentParser


class LostJobOwnershipError(Exception):
    """Raised when a worker attempts to process a job it no longer owns."""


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

    async def _get_owned_job_for_update(
        self,
        session: AsyncSession,
        job_id: uuid.UUID,
        claim_token: uuid.UUID,
    ) -> DocumentProcessingJob:
        """
        Lock the processing job and verify that the worker
        still owns the current processing attempt.
        """

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.id == job_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        job = result.scalar_one_or_none()

        if job is None:
            raise RuntimeError(f"Processing job not found: {job_id}")

        if job.status != "processing" or job.claim_token != claim_token:
            raise LostJobOwnershipError(f"Worker lost ownership of processing job: {job_id}")

        return job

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
            job.claim_token = None

        await session.flush()

    async def process_claimed_job(
        self,
        session: AsyncSession,
        job_id: uuid.UUID,
        claim_token: uuid.UUID,
    ) -> DocumentProcessingJob:
        """
        Execute an existing job that has already been claimed
        by a worker.

        This method never creates another processing job.
        """

        job = await self.job_repository.get_by_id(
            session=session,
            job_id=job_id,
        )

        if job is None:
            raise RuntimeError(f"Processing job not found: {job_id}")

        if job.status != "processing" or job.claim_token != claim_token:
            raise LostJobOwnershipError(f"Worker does not own processing job: {job_id}")

        try:
            # 1. Retrieve the associated document version.
            version = await session.get(
                DocumentVersion,
                job.document_version_id,
            )

            if version is None:
                raise RuntimeError("Document version not found for processing job")

            storage_path = version.storage_path
            file_type = version.file_type

            # 2. Resolve the original document.
            file_path = self._resolve_file_path(storage_path)

            # 3. Execute synchronous parsing outside the event loop.
            extracted_document = await run_in_threadpool(
                self.parser.parse,
                file_path,
            )

            extracted_text = extracted_document.full_text
            extracted_char_count = len(extracted_text)

            # Reacquire the job under a row lock and verify ownership.
            job = await self._get_owned_job_for_update(
                session=session,
                job_id=job_id,
                claim_token=claim_token,
            )

            # 4. Record parser information.
            job.parser_name = self._parser_name(file_type)

            # 5. Handle empty extraction.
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

            # 6. Persist extracted blocks.
            await self.block_repository.create_many(
                session=session,
                processing_job_id=job.id,
                extracted_document=extracted_document,
            )

            job.extracted_char_count = extracted_char_count

            # 7. Mark processing as successful.
            await self._transition(
                session=session,
                job=job,
                new_status="succeeded",
            )

            # Blocks and final job status commit together.
            await session.commit()

            return job

        except LostJobOwnershipError:
            await session.rollback()
            raise

        except Exception as exc:
            # Database failures are not document-processing failures.
            # Roll back and let the worker handle the infrastructure error.
            if isinstance(exc, SQLAlchemyError):
                await session.rollback()
                raise

            # Roll back incomplete extraction and persistence changes.
            await session.rollback()

            # Reload the job because rollback expires the previous ORM state.
            try:
                failed_job = await self._get_owned_job_for_update(
                    session=session,
                    job_id=job_id,
                    claim_token=claim_token,
                )
            except LostJobOwnershipError:
                await session.rollback()
                raise

            if failed_job is None:
                raise RuntimeError("Processing job disappeared during execution") from exc

            # Record the failed attempt first.
            await self._transition(
                session=session,
                job=failed_job,
                new_status="failed",
                error_code=type(exc).__name__,
                error_message=str(exc)[:2000],
            )

            # Schedule another attempt only for retryable errors.
            if self._is_retryable_error(exc):
                await self.job_repository.schedule_retry(
                    session=session,
                    job=failed_job,
                    max_attempts=settings.processing_max_attempts,
                    base_delay_seconds=(settings.processing_retry_base_delay_seconds),
                    max_delay_seconds=(settings.processing_retry_max_delay_seconds),
                )

            await session.commit()

            return failed_job

    async def process_document(
        self,
        session: AsyncSession,
        document_version: DocumentVersion,
    ) -> DocumentProcessingJob:
        """
        Compatibility method for existing direct-processing tests.

        Production workers should use process_claimed_job().
        """

        version_id = document_version.id

        job = await self.job_repository.create(
            session=session,
            document_version_id=version_id,
            attempt_number=1,
        )

        job_id = job.id
        claim_token = uuid.uuid4()
        job.claim_token = claim_token

        await self._transition(
            session=session,
            job=job,
            new_status="processing",
        )

        await session.commit()

        return await self.process_claimed_job(
            session=session,
            job_id=job_id,
            claim_token=claim_token,
        )

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        """
        Decide whether a processing failure may succeed on another attempt.

        Missing files and permission errors are permanent failures.
        Temporary I/O errors and timeouts may be retried.
        """
        if isinstance(exc, (FileNotFoundError, PermissionError)):
            return False

        return isinstance(exc, (TimeoutError, ConnectionError, OSError))

    @staticmethod
    def _parser_name(file_type: str) -> str:
        return {
            "pdf": "PyMuPDF",
            "docx": "python-docx",
            "txt": "UTF-8",
        }.get(file_type.lower(), "unknown")
