import uuid

import pytest

from atlas.db.models import Document, DocumentVersion


@pytest.mark.api
@pytest.mark.asyncio
async def test_create_document_returns_201(api_client):
    payload = {
        "filename": "boiler_manual.pdf",
        "file_type": "pdf",
        "checksum": "a" * 64,
        "storage_path": "documents/boiler/v1.pdf",
    }

    response = await api_client.post(
        "/api/v1/documents",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["filename"] == "boiler_manual.pdf"
    assert "file_type" not in data
    assert data["status"] == "processing"

    assert len(data["versions"]) == 1
    assert data["versions"][0]["version_number"] == 1
    assert data["versions"][0]["file_type"] == "pdf"


@pytest.mark.api
@pytest.mark.asyncio
async def test_create_document_rejects_invalid_checksum(api_client):
    payload = {
        "filename": "boiler_manual.pdf",
        "file_type": "pdf",
        "checksum": "invalid-checksum",
        "storage_path": "documents/boiler/v1.pdf",
    }

    response = await api_client.post(
        "/api/v1/documents",
        json=payload,
    )

    assert response.status_code == 422


@pytest.mark.api
@pytest.mark.asyncio
async def test_create_document_rejects_unsupported_file_type(api_client):
    payload = {
        "filename": "boiler_manual.xlsx",
        "file_type": "xlsx",
        "checksum": "a" * 64,
        "storage_path": "documents/boiler/v1.xlsx",
    }

    response = await api_client.post(
        "/api/v1/documents",
        json=payload,
    )

    assert response.status_code == 422


@pytest.mark.api
@pytest.mark.asyncio
async def test_get_document_returns_404_for_missing_id(api_client):
    missing_id = uuid.uuid4()

    response = await api_client.get(
        f"/api/v1/documents/{missing_id}",
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"


@pytest.mark.api
@pytest.mark.asyncio
async def test_get_document_returns_document_with_versions(
    api_client,
    db_session,
):
    document = Document(
        filename="pump_manual.pdf",
    )

    db_session.add(document)
    await db_session.flush()

    version = DocumentVersion(
        document_id=document.id,
        file_type="pdf",
        version_number=1,
        checksum="b" * 64,
        storage_path="documents/pump/v1.pdf",
    )

    db_session.add(version)
    await db_session.flush()

    response = await api_client.get(
        f"/api/v1/documents/{document.id}",
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(document.id)
    assert data["filename"] == "pump_manual.pdf"
    assert len(data["versions"]) == 1
    assert data["versions"][0]["file_type"] == "pdf"


@pytest.mark.api
@pytest.mark.asyncio
async def test_list_documents_returns_paginated_results(
    api_client,
    db_session,
):
    first = Document(
        filename="boiler_manual.pdf",
    )

    second = Document(
        filename="pump_manual.pdf",
    )

    db_session.add_all([first, second])
    await db_session.flush()

    response = await api_client.get(
        "/api/v1/documents?limit=1&offset=0",
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["items"]) == 1
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert data["total"] == 2


@pytest.mark.api
@pytest.mark.asyncio
async def test_list_documents_rejects_invalid_limit(api_client):
    response = await api_client.get(
        "/api/v1/documents?limit=500",
    )

    assert response.status_code == 422
