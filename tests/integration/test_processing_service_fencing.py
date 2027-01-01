import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

import atlas.documents.processing_service as processing_service_module
from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob, ExtractedBlock
from atlas.documents.processing_service import (
    LostJobOwnershipError,
    ProcessingService,
)


async def create_claimed_job(
    session,
    *,
    storage_path: str = "manual.txt",
) -> DocumentProcessingJob:
    """Create a processing job with an active ownership token."""

    unique_id = uuid.uuid4().hex

    document = Document(
        filename=f"fencing-{unique_id}.txt",
        status="processing",
    )
    session.add(document)
    await session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="txt",
        version_number=1,
        checksum=unique_id,
        storage_path=storage_path,
    )
    session.add(version)
    await session.flush()

    job = DocumentProcessingJob(
        document_version_id=version.id,
        attempt_number=1,
        status="processing",
        claim_token=uuid.uuid4(),
    )
    session.add(job)
    await session.flush()

    return job


async def revoke_job_ownership(
    session_factory,
    job_id: uuid.UUID,
) -> None:
    """
    Simulate stale-job recovery while a worker is parsing.

    Recovery invalidates the old ownership token and marks
    the processing attempt as timed out.
    """

    async with session_factory() as session:
        job = await session.get(DocumentProcessingJob, job_id)

        assert job is not None

        job.status = "timed_out"
        job.claim_token = None
        job.completed_at = datetime.now(UTC)
        job.error_code = "WORKER_TIMEOUT"
        job.error_message = "Processing job timed out during parsing."

        await session.commit()


@pytest.mark.asyncio
async def test_stale_worker_cannot_persist_extracted_blocks(
    test_engine,
    tmp_path,
    monkeypatch,
):
    """
    Verify that a worker losing ownership during parsing
    cannot persist extracted blocks or update job status.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    file_path = storage_dir / "manual.txt"
    file_path.write_text(
        "Boiler maintenance instructions",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )

    document_id = None
    job_id = None

    try:
        # Step 1: Create an actively claimed processing job.
        async with session_factory() as setup_session:
            job = await create_claimed_job(setup_session)

            document_id = (
                await setup_session.get(
                    DocumentVersion,
                    job.document_version_id,
                )
            ).document_id

            job_id = job.id
            claim_token = job.claim_token

            await setup_session.commit()

        service = ProcessingService()
        block_repository_called = False

        # Step 2: Simulate ownership being revoked while parsing.
        async def fake_run_in_threadpool(parser, path: Path):
            assert path == file_path

            await revoke_job_ownership(
                session_factory=session_factory,
                job_id=job_id,
            )

            return SimpleNamespace(
                full_text="Extracted boiler maintenance instructions",
            )

        async def fake_create_many(**kwargs):
            nonlocal block_repository_called
            block_repository_called = True

        monkeypatch.setattr(
            processing_service_module,
            "run_in_threadpool",
            fake_run_in_threadpool,
        )

        monkeypatch.setattr(
            service.block_repository,
            "create_many",
            fake_create_many,
        )

        # Step 3: Execute the stale worker.
        async with session_factory() as processing_session:
            with pytest.raises(LostJobOwnershipError):
                await service.process_claimed_job(
                    session=processing_session,
                    job_id=job_id,
                    claim_token=claim_token,
                )

        # Step 4: Verify that extracted blocks were never persisted.
        assert block_repository_called is False

        async with session_factory() as verify_session:
            job = await verify_session.get(
                DocumentProcessingJob,
                job_id,
            )

            assert job is not None
            assert job.status == "timed_out"
            assert job.claim_token is None
            assert job.error_code == "WORKER_TIMEOUT"

            result = await verify_session.execute(
                select(ExtractedBlock).where(ExtractedBlock.processing_job_id == job_id)
            )

            assert result.scalars().all() == []

    finally:
        if document_id is not None:
            async with session_factory() as cleanup_session:
                document = await cleanup_session.get(
                    Document,
                    document_id,
                )

                if document is not None:
                    await cleanup_session.delete(document)
                    await cleanup_session.commit()


@pytest.mark.asyncio
async def test_stale_worker_cannot_mark_job_failed_or_schedule_retry(
    test_engine,
    tmp_path,
    monkeypatch,
):
    """
    Verify that a parsing exception from a stale worker
    cannot overwrite the recovered job status or schedule a retry.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    file_path = storage_dir / "manual.txt"
    file_path.write_text(
        "Boiler maintenance instructions",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_max_attempts",
        3,
    )

    document_id = None
    job_id = None

    try:
        # Step 1: Create an actively claimed processing job.
        async with session_factory() as setup_session:
            job = await create_claimed_job(setup_session)

            version = await setup_session.get(
                DocumentVersion,
                job.document_version_id,
            )

            document_id = version.document_id
            job_id = job.id
            claim_token = job.claim_token

            await setup_session.commit()

        service = ProcessingService()

        # Step 2: Simulate ownership loss followed by a parser error.
        async def fake_run_in_threadpool(parser, path: Path):
            assert path == file_path

            await revoke_job_ownership(
                session_factory=session_factory,
                job_id=job_id,
            )

            raise ValueError("Parser failed after ownership was revoked")

        monkeypatch.setattr(
            processing_service_module,
            "run_in_threadpool",
            fake_run_in_threadpool,
        )

        # Step 3: Execute the stale worker.
        async with session_factory() as processing_session:
            with pytest.raises(LostJobOwnershipError):
                await service.process_claimed_job(
                    session=processing_session,
                    job_id=job_id,
                    claim_token=claim_token,
                )

        # Step 4: Verify that the stale worker did not overwrite recovery.
        async with session_factory() as verify_session:
            job = await verify_session.get(
                DocumentProcessingJob,
                job_id,
            )

            assert job is not None
            assert job.status == "timed_out"
            assert job.claim_token is None
            assert job.error_code == "WORKER_TIMEOUT"
            assert job.next_retry_at is None

            result = await verify_session.execute(
                select(ExtractedBlock).where(ExtractedBlock.processing_job_id == job_id)
            )

            assert result.scalars().all() == []

    finally:
        if document_id is not None:
            async with session_factory() as cleanup_session:
                document = await cleanup_session.get(
                    Document,
                    document_id,
                )

                if document is not None:
                    await cleanup_session.delete(document)
                    await cleanup_session.commit()
