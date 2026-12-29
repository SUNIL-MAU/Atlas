import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.db.repositories.processing import ProcessingJobRepository


async def create_processing_job(
    session,
    *,
    status: str = "failed",
    attempt_number: int = 1,
    next_retry_at: datetime | None = None,
) -> DocumentProcessingJob:
    """Create a document version and processing job for retry tests."""

    unique_id = uuid.uuid4().hex

    document = Document(
        filename=f"retry-{unique_id}.txt",
    )
    session.add(document)
    await session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="txt",
        version_number=1,
        checksum=unique_id,
        storage_path=f"documents/{unique_id}.txt",
    )
    session.add(version)
    await session.flush()

    job = DocumentProcessingJob(
        document_version_id=version.id,
        attempt_number=attempt_number,
        status=status,
        next_retry_at=next_retry_at,
    )
    session.add(job)
    await session.flush()

    return job


@pytest.mark.asyncio
async def test_schedule_retry_sets_retrying_status_and_backoff(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="failed",
        attempt_number=1,
    )

    before = datetime.now(UTC)

    scheduled = await repository.schedule_retry(
        session=db_session,
        job=job,
        max_attempts=3,
        base_delay_seconds=30,
        max_delay_seconds=300,
    )

    after = datetime.now(UTC)

    assert scheduled is True
    assert job.status == "retrying"
    assert job.next_retry_at is not None

    expected_minimum = before + timedelta(seconds=30)
    expected_maximum = after + timedelta(seconds=30)

    assert expected_minimum <= job.next_retry_at <= expected_maximum


@pytest.mark.asyncio
async def test_schedule_retry_uses_exponential_backoff(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="failed",
        attempt_number=2,
    )

    before = datetime.now(UTC)

    await repository.schedule_retry(
        session=db_session,
        job=job,
        max_attempts=3,
        base_delay_seconds=30,
        max_delay_seconds=300,
    )

    after = datetime.now(UTC)

    assert job.status == "retrying"

    expected_minimum = before + timedelta(seconds=60)
    expected_maximum = after + timedelta(seconds=60)

    assert expected_minimum <= job.next_retry_at <= expected_maximum


@pytest.mark.asyncio
async def test_schedule_retry_respects_maximum_delay(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="failed",
        attempt_number=5,
    )

    before = datetime.now(UTC)

    await repository.schedule_retry(
        session=db_session,
        job=job,
        max_attempts=6,
        base_delay_seconds=30,
        max_delay_seconds=300,
    )

    after = datetime.now(UTC)

    expected_minimum = before + timedelta(seconds=300)
    expected_maximum = after + timedelta(seconds=300)

    assert job.status == "retrying"
    assert expected_minimum <= job.next_retry_at <= expected_maximum


@pytest.mark.asyncio
async def test_schedule_retry_does_not_exceed_max_attempts(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="failed",
        attempt_number=3,
    )

    scheduled = await repository.schedule_retry(
        session=db_session,
        job=job,
        max_attempts=3,
        base_delay_seconds=30,
        max_delay_seconds=300,
    )

    assert scheduled is False
    assert job.status == "failed"
    assert job.next_retry_at is None


@pytest.mark.asyncio
async def test_schedule_due_retries_creates_next_attempt(db_session):
    repository = ProcessingJobRepository()

    previous_job = await create_processing_job(
        db_session,
        status="retrying",
        attempt_number=1,
        next_retry_at=datetime.now(UTC) - timedelta(seconds=10),
    )

    new_jobs = await repository.schedule_due_retries(
        session=db_session,
        max_attempts=3,
        batch_size=100,
    )

    assert len(new_jobs) == 1

    new_job = new_jobs[0]

    assert new_job.document_version_id == previous_job.document_version_id
    assert new_job.attempt_number == 2
    assert new_job.status == "queued"

    assert previous_job.status == "retrying"
    assert previous_job.next_retry_at is None


@pytest.mark.asyncio
async def test_schedule_due_retries_ignores_future_retries(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="retrying",
        attempt_number=1,
        next_retry_at=datetime.now(UTC) + timedelta(minutes=5),
    )

    new_jobs = await repository.schedule_due_retries(
        session=db_session,
        max_attempts=3,
        batch_size=100,
    )

    assert new_jobs == []
    assert job.status == "retrying"
    assert job.next_retry_at is not None


@pytest.mark.asyncio
async def test_schedule_due_retries_does_not_create_duplicate_attempts(
    db_session,
):
    repository = ProcessingJobRepository()

    previous_job = await create_processing_job(
        db_session,
        status="retrying",
        attempt_number=1,
        next_retry_at=datetime.now(UTC) - timedelta(seconds=10),
    )

    first_dispatch = await repository.schedule_due_retries(
        session=db_session,
        max_attempts=3,
    )

    second_dispatch = await repository.schedule_due_retries(
        session=db_session,
        max_attempts=3,
    )

    assert len(first_dispatch) == 1
    assert second_dispatch == []

    result = await db_session.execute(
        select(DocumentProcessingJob).where(
            DocumentProcessingJob.document_version_id == previous_job.document_version_id
        )
    )

    jobs = list(result.scalars().all())

    assert len(jobs) == 2
    assert sorted(job.attempt_number for job in jobs) == [1, 2]


@pytest.mark.asyncio
async def test_schedule_due_retries_respects_max_attempts(db_session):
    repository = ProcessingJobRepository()

    job = await create_processing_job(
        db_session,
        status="retrying",
        attempt_number=3,
        next_retry_at=datetime.now(UTC) - timedelta(seconds=10),
    )

    new_jobs = await repository.schedule_due_retries(
        session=db_session,
        max_attempts=3,
    )

    assert new_jobs == []
    assert job.next_retry_at is None
    assert job.status == "retrying"
