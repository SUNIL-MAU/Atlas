import uuid
from pathlib import Path

import pytest

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import DocumentProcessingJob
from atlas.documents.processing_service import ProcessingService


async def create_processing_job(
    session,
    *,
    attempt_number: int = 1,
    storage_path: str = "manual.txt",
) -> DocumentProcessingJob:
    """Create a document version and an already-claimed processing job."""

    unique_id = uuid.uuid4().hex
    claim_token = uuid.uuid4()

    document = Document(
        filename=f"service-retry-{unique_id}.txt",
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
        attempt_number=attempt_number,
        status="processing",
        claim_token=claim_token,
    )
    session.add(job)
    await session.flush()

    return job


@pytest.mark.asyncio
async def test_retryable_io_error_schedules_retry(
    db_session,
    tmp_path,
    monkeypatch,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    file_path = storage_dir / "manual.txt"
    file_path.write_text("Boiler maintenance instructions", encoding="utf-8")

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_max_attempts",
        3,
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_retry_base_delay_seconds",
        30,
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_retry_max_delay_seconds",
        300,
    )

    job = await create_processing_job(db_session)
    claim_token = job.claim_token
    await db_session.commit()

    service = ProcessingService()

    def raise_temporary_io_error(path: Path):
        raise OSError("Temporary storage read failure")

    monkeypatch.setattr(
        service.parser,
        "parse",
        raise_temporary_io_error,
    )

    result = await service.process_claimed_job(
        session=db_session,
        job_id=job.id,
        claim_token=claim_token,
    )

    assert result.status == "retrying"
    assert result.error_code == "OSError"
    assert result.claim_token is None
    assert result.next_retry_at is not None


@pytest.mark.asyncio
async def test_missing_source_file_is_not_retried(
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

    job = await create_processing_job(
        db_session,
        storage_path="missing.txt",
    )
    claim_token = job.claim_token
    await db_session.commit()

    service = ProcessingService()

    result = await service.process_claimed_job(
        session=db_session,
        job_id=job.id,
        claim_token=claim_token,
    )

    assert result.status == "failed"
    assert result.error_code == "FileNotFoundError"
    assert result.claim_token is None
    assert result.next_retry_at is None


@pytest.mark.asyncio
async def test_retryable_error_does_not_exceed_max_attempts(
    db_session,
    tmp_path,
    monkeypatch,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    file_path = storage_dir / "manual.txt"
    file_path.write_text("Boiler maintenance instructions", encoding="utf-8")

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_max_attempts",
        3,
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_retry_base_delay_seconds",
        30,
    )
    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.processing_retry_max_delay_seconds",
        300,
    )

    job = await create_processing_job(
        db_session,
        attempt_number=3,
    )
    claim_token = job.claim_token
    await db_session.commit()

    service = ProcessingService()

    def raise_temporary_io_error(path: Path):
        raise OSError("Temporary storage read failure")

    monkeypatch.setattr(
        service.parser,
        "parse",
        raise_temporary_io_error,
    )

    result = await service.process_claimed_job(
        session=db_session,
        job_id=job.id,
        claim_token=claim_token,
    )

    assert result.status == "failed"
    assert result.error_code == "OSError"
    assert result.claim_token is None
    assert result.next_retry_at is None


@pytest.mark.asyncio
async def test_value_error_is_not_retried(
    db_session,
    tmp_path,
    monkeypatch,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()

    file_path = storage_dir / "manual.txt"
    file_path.write_text("Boiler maintenance instructions", encoding="utf-8")

    monkeypatch.setattr(
        "atlas.documents.processing_service.settings.storage_dir",
        str(storage_dir),
    )

    job = await create_processing_job(db_session)
    claim_token = job.claim_token
    await db_session.commit()

    service = ProcessingService()

    def raise_invalid_document_error(path: Path):
        raise ValueError("Invalid document content")

    monkeypatch.setattr(
        service.parser,
        "parse",
        raise_invalid_document_error,
    )

    result = await service.process_claimed_job(
        session=db_session,
        job_id=job.id,
        claim_token=claim_token,
    )

    assert result.status == "failed"
    assert result.error_code == "ValueError"
    assert result.claim_token is None
    assert result.next_retry_at is None
