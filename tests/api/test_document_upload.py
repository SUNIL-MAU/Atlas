from io import BytesIO

import pytest
from sqlalchemy import select

from atlas.db.models.processing import DocumentProcessingJob


@pytest.mark.api
@pytest.mark.asyncio
async def test_upload_pdf_creates_document(api_client, db_session):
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

    assert response.status_code == 202

    data = response.json()

    assert data["filename"] == "boiler_manual.pdf"
    assert "file_type" not in data
    assert data["status"] == "processing"
    assert len(data["versions"]) == 1
    assert data["versions"][0]["file_type"] == "pdf"
    assert data["versions"][0]["checksum"]

    # Verify that the upload created a queued processing job.
    result = await db_session.execute(
        select(DocumentProcessingJob).where(
            DocumentProcessingJob.document_version_id == data["versions"][0]["id"]
        )
    )

    job = result.scalar_one()

    assert job.status == "queued"
    assert job.attempt_number == 1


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
