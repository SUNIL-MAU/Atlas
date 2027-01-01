import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.workers import document_processing as worker_module


@pytest.mark.asyncio
async def test_worker_dispatches_and_claims_due_retry(
    test_engine,
    monkeypatch,
):
    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    unique_id = uuid.uuid4().hex
    document_id = None
    previous_job_id = None
    version_id = None

    try:
        # Step 1: Create a previously failed attempt with a due retry.
        async with session_factory() as setup_session:
            document = Document(
                filename=f"worker-retry-{unique_id}.txt",
                status="processing",
            )
            setup_session.add(document)
            await setup_session.flush()

            document_id = document.id

            version = DocumentVersion(
                document_id=document.id,
                file_type="txt",
                version_number=1,
                checksum=unique_id,
                storage_path=f"documents/{unique_id}.txt",
            )
            setup_session.add(version)
            await setup_session.flush()

            version_id = version.id

            previous_job = DocumentProcessingJob(
                document_version_id=version.id,
                attempt_number=1,
                status="retrying",
                next_retry_at=datetime.now(UTC) - timedelta(seconds=10),
            )
            setup_session.add(previous_job)
            await setup_session.flush()

            previous_job_id = previous_job.id

            await setup_session.commit()

        # Step 2: Make the worker use the isolated test database.
        monkeypatch.setattr(
            worker_module,
            "AsyncSessionFactory",
            session_factory,
        )

        worker = worker_module.DocumentProcessingWorker()

        # We test scheduling and claiming here, not document parsing.
        # The processing service is replaced with a lightweight async stub.
        processed_jobs = []

        async def fake_process_claimed_job(
            session,
            job_id,
            claim_token,
        ):
            processed_jobs.append(
                {
                    "job_id": job_id,
                    "claim_token": claim_token,
                }
            )
            return SimpleNamespace(status="succeeded")

        worker.processing_service.process_claimed_job = fake_process_claimed_job

        # Step 3: Run one worker cycle.
        result = await worker.run_once()

        assert result is True
        assert len(processed_jobs) == 1

        # Step 4: Verify the database state.
        async with session_factory() as verify_session:
            query = await verify_session.execute(
                select(DocumentProcessingJob)
                .where(DocumentProcessingJob.document_version_id == version_id)
                .order_by(DocumentProcessingJob.attempt_number.asc())
            )

            jobs = list(query.scalars().all())

            assert len(jobs) == 2

            original_job = jobs[0]
            retry_job = jobs[1]

            assert original_job.id == previous_job_id
            assert original_job.status == "retrying"
            assert original_job.next_retry_at is None

            assert retry_job.attempt_number == 2
            assert retry_job.status == "processing"
            assert retry_job.claim_token is not None

            # Verify the worker passed the correct job ID and ownership token.
            assert processed_jobs[0]["job_id"] == retry_job.id
            assert processed_jobs[0]["claim_token"] == retry_job.claim_token

    finally:
        # Remove committed test data.
        if document_id is not None:
            async with session_factory() as cleanup_session:
                document = await cleanup_session.get(
                    Document,
                    document_id,
                )

                if document is not None:
                    await cleanup_session.delete(document)
                    await cleanup_session.commit()
