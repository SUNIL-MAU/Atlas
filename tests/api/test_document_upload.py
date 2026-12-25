from io import BytesIO

import pytest


@pytest.mark.api
@pytest.mark.asyncio
async def test_upload_pdf_creates_document(api_client):
    content = b"%PDF-1.7\nAtlas boiler maintenance manual"

    response = await api_client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "boiler_manual.pdf",
                BytesIO(content),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["filename"] == "boiler_manual.pdf"
    assert "file_type" not in data
    assert data["status"] == "processing"
    assert len(data["versions"]) == 1
    assert data["versions"][0]["file_type"] == "pdf"
    assert data["versions"][0]["checksum"]


@pytest.mark.api
@pytest.mark.asyncio
async def test_upload_rejects_unsupported_file(api_client):
    response = await api_client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "malware.exe",
                BytesIO(b"some content"),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400


@pytest.mark.api
@pytest.mark.asyncio
async def test_upload_rejects_invalid_pdf(api_client):
    response = await api_client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "manual.pdf",
                BytesIO(b"This is not a PDF"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400
