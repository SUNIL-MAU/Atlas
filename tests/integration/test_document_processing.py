import pymupdf
import pytest
from sqlalchemy import select

from atlas.db.models.document import Document, DocumentVersion
from atlas.db.models.processing import ExtractedBlock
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
