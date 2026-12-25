import pymupdf
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import (
    DocumentProcessingJob,
    ExtractedBlock,
)
from atlas.db.repositories.processing import ProcessingJobRepository
from atlas.documents.processing_service import ProcessingService


@pytest.mark.asyncio
async def test_process_txt_document_persists_extracted_blocks(
    db_session,
    tmp_path,
    monkeypatch,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )

    content = "Boiler Maintenance Manual\n\nInspect pressure relief valves every 30 days."

    file_path = storage_dir / "manual.txt"
    file_path.write_text(content, encoding="utf-8")

    document = Document(
        filename="manual.txt",
        status="processing",
    )

    db_session.add(document)
    await db_session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="txt",
        version_number=1,
        checksum="a" * 64,
        storage_path="manual.txt",
    )

    db_session.add(version)
    await db_session.flush()

    service = ProcessingService()

    job = await service.process_document(
        db_session,
        version,
    )

    assert job.status == "succeeded"
    assert job.extracted_char_count == len(content)

    result = await db_session.execute(
        select(ExtractedBlock).where(ExtractedBlock.processing_job_id == job.id)
    )

    blocks = list(result.scalars().all())

    assert len(blocks) == 2
    assert blocks[0].block_index == 0
    assert blocks[1].block_index == 1

    assert "Boiler Maintenance Manual" in blocks[0].text
    assert "pressure relief valves" in blocks[1].text


@pytest.mark.asyncio
async def test_processing_job_requires_ocr_for_empty_pdf(
    db_session,
    tmp_path,
    monkeypatch,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )

    file_path = storage_dir / "scanned.pdf"

    document_pdf = pymupdf.open()
    document_pdf.new_page()
    document_pdf.save(file_path)
    document_pdf.close()

    document = Document(
        filename="scanned.pdf",
        status="processing",
    )

    db_session.add(document)
    await db_session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="pdf",
        version_number=1,
        checksum="b" * 64,
        storage_path="scanned.pdf",
    )

    db_session.add(version)
    await db_session.flush()

    service = ProcessingService()

    job = await service.process_document(
        db_session,
        version,
    )

    assert job.status == "needs_ocr"
    assert job.extracted_char_count == 0

    result = await db_session.execute(
        select(ExtractedBlock).where(ExtractedBlock.processing_job_id == job.id)
    )

    assert result.scalars().all() == []


async def create_queued_job(
    session,
    filename: str = "manual.txt",
    checksum: str = "c" * 64,
) -> DocumentProcessingJob:
    document = Document(
        filename=filename,
        status="processing",
    )

    session.add(document)
    await session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="txt",
        version_number=1,
        checksum=checksum,
        storage_path=filename,
    )

    session.add(version)
    await session.flush()

    job = DocumentProcessingJob(
        document_version_id=version.id,
        attempt_number=1,
        status="queued",
    )

    session.add(job)
    await session.flush()

    return job


@pytest.mark.asyncio
async def test_claim_next_queued_job(db_session):
    repository = ProcessingJobRepository()

    queued_job = await create_queued_job(db_session)

    claimed_job = await repository.claim_next_queued(db_session)

    assert claimed_job is not None
    assert claimed_job.id == queued_job.id
    assert claimed_job.status == "processing"
    assert claimed_job.started_at is not None


@pytest.mark.asyncio
async def test_claim_next_queued_returns_none(db_session):
    repository = ProcessingJobRepository()

    claimed_job = await repository.claim_next_queued(db_session)

    assert claimed_job is None


@pytest.mark.asyncio
async def test_workers_skip_locked_jobs(test_engine):
    """
    Verify that two independent PostgreSQL sessions cannot
    claim the same queued job.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    repository = ProcessingJobRepository()

    document_ids = []

    try:
        # Create two queued jobs and commit them so both
        # independent worker sessions can see them.
        async with session_factory() as setup_session:
            first_job = await create_queued_job(
                setup_session,
                filename="first.txt",
                checksum="a" * 64,
            )

            second_job = await create_queued_job(
                setup_session,
                filename="second.txt",
                checksum="b" * 64,
            )

            document_ids = [
                first_job.document_version_id,
                second_job.document_version_id,
            ]

            await setup_session.commit()

        # Resolve the actual expected queue order using the
        # same ordering as the repository.
        async with session_factory() as setup_session:
            result = await setup_session.execute(
                select(DocumentProcessingJob)
                .where(DocumentProcessingJob.document_version_id.in_(document_ids))
                .order_by(
                    DocumentProcessingJob.created_at.asc(),
                    DocumentProcessingJob.id.asc(),
                )
            )

            expected_job_ids = [job.id for job in result.scalars().all()]

        # Two independent worker sessions.
        async with (
            session_factory() as worker_a,
            session_factory() as worker_b,
        ):
            await worker_a.begin()
            await worker_b.begin()

            # Worker A locks and claims the first available job.
            job_a = await repository.claim_next_queued(worker_a)

            assert job_a is not None
            assert job_a.id == expected_job_ids[0]

            # Worker B skips the row locked by Worker A
            # and claims the next available job.
            job_b = await repository.claim_next_queued(worker_b)

            assert job_b is not None
            assert job_b.id == expected_job_ids[1]

            assert job_a.id != job_b.id
            assert job_a.status == "processing"
            assert job_b.status == "processing"

            await worker_b.commit()
            await worker_a.commit()

    finally:
        # Remove committed test records.
        # document_ids contains DocumentVersion IDs, so
        # resolve their parent Document IDs before deletion.
        if document_ids:
            async with session_factory() as cleanup_session:
                result = await cleanup_session.execute(
                    select(DocumentVersion.document_id).where(DocumentVersion.id.in_(document_ids))
                )

                parent_document_ids = list(result.scalars().all())

                if parent_document_ids:
                    from sqlalchemy import delete

                    await cleanup_session.execute(
                        delete(Document).where(Document.id.in_(parent_document_ids))
                    )

                    await cleanup_session.commit()
