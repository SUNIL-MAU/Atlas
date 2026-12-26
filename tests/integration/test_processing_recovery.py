import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.db.repositories.processing import ProcessingJobRepository


async def create_processing_job(
    session,
    *,
    status: str = "processing",
    started_at: datetime | None = None,
) -> DocumentProcessingJob:
    """Create a document version and its processing job for testing."""

    unique_id = uuid.uuid4().hex

    document = Document(
        filename=f"recovery-{unique_id}.txt",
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
        attempt_number=1,
        status=status,
        started_at=started_at,
    )
    session.add(job)
    await session.flush()

    return job


@pytest.mark.asyncio
async def test_recover_stale_job(db_session):
    repository = ProcessingJobRepository()

    stale_started_at = datetime.now(UTC) - timedelta(minutes=20)

    job = await create_processing_job(
        db_session,
        status="processing",
        started_at=stale_started_at,
    )

    recovered_jobs = await repository.recover_stale_jobs(
        session=db_session,
        timeout_seconds=900,
    )

    assert len(recovered_jobs) == 1
    assert recovered_jobs[0].id == job.id
    assert recovered_jobs[0].status == "timed_out"
    assert recovered_jobs[0].error_code == "WORKER_TIMEOUT"
    assert recovered_jobs[0].completed_at is not None


@pytest.mark.asyncio
async def test_recent_job_is_not_recovered(db_session):
    repository = ProcessingJobRepository()

    recent_started_at = datetime.now(UTC) - timedelta(minutes=5)

    job = await create_processing_job(
        db_session,
        status="processing",
        started_at=recent_started_at,
    )

    recovered_jobs = await repository.recover_stale_jobs(
        session=db_session,
        timeout_seconds=900,
    )

    assert recovered_jobs == []
    assert job.status == "processing"
    assert job.completed_at is None


@pytest.mark.asyncio
async def test_completed_job_is_not_recovered(db_session):
    repository = ProcessingJobRepository()

    old_started_at = datetime.now(UTC) - timedelta(hours=1)

    job = await create_processing_job(
        db_session,
        status="succeeded",
        started_at=old_started_at,
    )

    recovered_jobs = await repository.recover_stale_jobs(
        session=db_session,
        timeout_seconds=900,
    )

    assert recovered_jobs == []
    assert job.status == "succeeded"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "timeout_seconds,batch_size",
    [
        (0, 100),
        (-1, 100),
        (900, 0),
        (900, -1),
    ],
)
async def test_recovery_rejects_invalid_configuration(
    db_session,
    timeout_seconds,
    batch_size,
):
    repository = ProcessingJobRepository()

    with pytest.raises(ValueError):
        await repository.recover_stale_jobs(
            session=db_session,
            timeout_seconds=timeout_seconds,
            batch_size=batch_size,
        )


@pytest.mark.asyncio
async def test_two_workers_do_not_recover_same_job(test_engine):
    repository = ProcessingJobRepository()

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    # Create and commit a stale job so both workers can see it.
    async with session_factory() as setup_session:
        async with setup_session.begin():
            job = await create_processing_job(
                setup_session,
                status="processing",
                started_at=datetime.now(UTC) - timedelta(minutes=20),
            )
            job_id = job.id
            document_version_id = job.document_version_id

    # Worker A locks and recovers the stale job.
    async with session_factory() as worker_a:
        async with worker_a.begin():
            recovered_by_a = await repository.recover_stale_jobs(
                session=worker_a,
                timeout_seconds=900,
            )

            assert len(recovered_by_a) == 1
            assert recovered_by_a[0].id == job_id

            # Worker A still holds its transaction and row lock.
            # Worker B must skip this locked job.
            async with session_factory() as worker_b:
                async with worker_b.begin():
                    recovered_by_b = await repository.recover_stale_jobs(
                        session=worker_b,
                        timeout_seconds=900,
                    )

                    assert recovered_by_b == []

    # Verify the committed result.
    async with session_factory() as verify_session:
        result = await verify_session.execute(
            select(DocumentProcessingJob).where(DocumentProcessingJob.id == job_id)
        )
        recovered_job = result.scalar_one()

        assert recovered_job.status == "timed_out"

        # Clean up the test document and its dependent records.
        version = await verify_session.get(
            DocumentVersion,
            document_version_id,
        )
        document = await verify_session.get(
            Document,
            version.document_id,
        )

        await verify_session.delete(document)
        await verify_session.commit()
