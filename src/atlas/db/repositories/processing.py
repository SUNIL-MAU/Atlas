import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.models.processing import DocumentProcessingJob
from atlas.documents.lifecycle import validate_transition


class ProcessingJobRepository:
    async def create(
        self,
        session: AsyncSession,
        document_version_id: uuid.UUID,
        attempt_number: int = 1,
    ) -> DocumentProcessingJob:

        job = DocumentProcessingJob(
            document_version_id=document_version_id,
            attempt_number=attempt_number,
            status="queued",
        )

        session.add(job)

        await session.flush()
        await session.refresh(job)

        return job

    async def claim_next_queued(
        self,
        session: AsyncSession,
    ) -> DocumentProcessingJob | None:
        """
        Atomically claim the oldest available queued processing job.

        The caller owns the transaction and must commit before
        starting document parsing.
        """

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.status == "queued")
            .order_by(
                DocumentProcessingJob.created_at.asc(),
                DocumentProcessingJob.id.asc(),
            )
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        job = result.scalar_one_or_none()

        if job is None:
            return None

        validate_transition(job.status, "processing")

        job.status = "processing"
        job.started_at = datetime.now(UTC)
        job.error_code = None
        job.error_message = None

        await session.flush()

        return job

    async def recover_stale_jobs(
        self,
        session: AsyncSession,
        timeout_seconds: int,
        batch_size: int = 100,
    ) -> list[DocumentProcessingJob]:
        """
        Mark processing jobs as timed out when they exceed
        the configured processing timeout.

        The caller owns the transaction and must commit
        the recovered jobs.
        """

        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")

        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        now = datetime.now(UTC)
        timeout_threshold = now - timedelta(seconds=timeout_seconds)

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.status == "processing",
                DocumentProcessingJob.started_at <= timeout_threshold,
            )
            .order_by(
                DocumentProcessingJob.started_at.asc(),
                DocumentProcessingJob.id.asc(),
            )
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )

        stale_jobs = list(result.scalars().all())

        for job in stale_jobs:
            validate_transition(job.status, "timed_out")

            job.status = "timed_out"
            job.completed_at = now
            job.error_code = "WORKER_TIMEOUT"
            job.error_message = (
                f"Processing exceeded the configured timeout of {timeout_seconds} seconds."
            )

        await session.flush()

        return stale_jobs

    async def update(
        self,
        session: AsyncSession,
        job: DocumentProcessingJob,
    ) -> DocumentProcessingJob:
        await session.flush()
        await session.refresh(job)
        return job

    async def get_by_id(
        self,
        session: AsyncSession,
        job_id: uuid.UUID,
    ) -> DocumentProcessingJob | None:

        result = await session.execute(
            select(DocumentProcessingJob).where(DocumentProcessingJob.id == job_id)
        )

        return result.scalar_one_or_none()

    async def get_latest_for_version(
        self,
        session: AsyncSession,
        document_version_id: uuid.UUID,
    ) -> DocumentProcessingJob | None:

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.document_version_id == document_version_id)
            .order_by(DocumentProcessingJob.attempt_number.desc())
            .limit(1)
        )

        return result.scalar_one_or_none()
