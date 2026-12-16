import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from atlas.db.models import Document, DocumentVersion
from atlas.documents.repository import DocumentRepository


@pytest.mark.integration
@pytest.mark.asyncio
async def test_create_document(db_session):
    repository = DocumentRepository()

    document = Document(
        filename="boiler_manual.pdf",
        file_type="pdf",
    )

    created = await repository.create(db_session, document)

    assert created.id is not None
    assert created.filename == "boiler_manual.pdf"
    assert created.file_type == "pdf"
    assert created.status == "processing"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_get_document_by_id(db_session):
    repository = DocumentRepository()

    document = Document(
        filename="pump_manual.pdf",
        file_type="pdf",
    )

    created = await repository.create(db_session, document)

    retrieved = await repository.get_by_id(
        db_session,
        created.id,
    )

    assert retrieved is not None
    assert retrieved.id == created.id
    assert retrieved.filename == "pump_manual.pdf"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_get_nonexistent_document_returns_none(db_session):
    repository = DocumentRepository()

    result = await repository.get_by_id(
        db_session,
        uuid.uuid4(),
    )

    assert result is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_list_documents(db_session):
    repository = DocumentRepository()

    first = Document(
        filename="boiler_manual.pdf",
        file_type="pdf",
    )

    second = Document(
        filename="pump_manual.pdf",
        file_type="pdf",
    )

    await repository.create(db_session, first)
    await repository.create(db_session, second)

    documents = await repository.list_documents(
        db_session,
        limit=10,
        offset=0,
    )

    assert len(documents) == 2


@pytest.mark.integration
@pytest.mark.asyncio
async def test_document_version_has_foreign_key(db_session):
    document = Document(
        filename="compressor_manual.pdf",
        file_type="pdf",
    )

    db_session.add(document)
    await db_session.flush()

    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        checksum="a" * 64,
        storage_path="documents/compressor/v1.pdf",
    )

    db_session.add(version)
    await db_session.flush()

    assert version.id is not None
    assert version.document_id == document.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_duplicate_document_version_number_is_rejected(db_session):
    document = Document(
        filename="motor_manual.pdf",
        file_type="pdf",
    )

    db_session.add(document)
    await db_session.flush()

    first_version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        checksum="a" * 64,
        storage_path="documents/motor/v1.pdf",
    )

    db_session.add(first_version)
    await db_session.flush()

    duplicate_version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        checksum="b" * 64,
        storage_path="documents/motor/duplicate.pdf",
    )

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            db_session.add(duplicate_version)
            await db_session.flush()
