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
        job.claim_token = uuid.uuid4()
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
            job.claim_token = None
            job.completed_at = now
            job.error_code = "WORKER_TIMEOUT"
            job.error_message = (
                f"Processing exceeded the configured timeout of {timeout_seconds} seconds."
            )

        await session.flush()

        return stale_jobs

    async def schedule_retry(
        self,
        session: AsyncSession,
        job: DocumentProcessingJob,
        max_attempts: int,
        base_delay_seconds: int,
        max_delay_seconds: int,
    ) -> bool:
        """
        Schedule another attempt for a retryable failed job.

        Returns False when the attempt limit has been reached.
        The caller owns the transaction.
        """
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        if base_delay_seconds <= 0:
            raise ValueError("base_delay_seconds must be greater than zero")

        if max_delay_seconds <= 0:
            raise ValueError("max_delay_seconds must be greater than zero")

        if job.status not in {"failed", "timed_out"}:
            raise ValueError(f"Cannot schedule retry for job with status: {job.status}")

        if job.attempt_number >= max_attempts:
            return False

        delay_seconds = min(
            base_delay_seconds * (2 ** (job.attempt_number - 1)),
            max_delay_seconds,
        )

        validate_transition(job.status, "retrying")

        job.status = "retrying"
        job.next_retry_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)

        await session.flush()

        return True

    async def schedule_due_retries(
        self,
        session: AsyncSession,
        max_attempts: int,
        batch_size: int = 100,
    ) -> list[DocumentProcessingJob]:
        """
        Create new queued attempts for retries whose scheduled time
        has arrived.

        The caller owns the transaction and must commit the new jobs.
        """
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        now = datetime.now(UTC)

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.status == "retrying",
                DocumentProcessingJob.next_retry_at.is_not(None),
                DocumentProcessingJob.next_retry_at <= now,
            )
            .order_by(
                DocumentProcessingJob.next_retry_at.asc(),
                DocumentProcessingJob.id.asc(),
            )
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )

        due_jobs = list(result.scalars().all())
        new_jobs: list[DocumentProcessingJob] = []

        for previous_job in due_jobs:
            # Defensive check: do not exceed the configured attempt limit.
            if previous_job.attempt_number >= max_attempts:
                previous_job.next_retry_at = None
                continue

            next_job = DocumentProcessingJob(
                document_version_id=previous_job.document_version_id,
                attempt_number=previous_job.attempt_number + 1,
                status="queued",
            )

            session.add(next_job)

            # Clearing this value marks the retry as dispatched.
            # It prevents another scheduler pass from creating a duplicate.
            previous_job.next_retry_at = None

            new_jobs.append(next_job)

        await session.flush()

        return new_jobs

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
