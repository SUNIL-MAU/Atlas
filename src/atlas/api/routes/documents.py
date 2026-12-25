import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.session import get_db
from atlas.documents.ingestion import DocumentIngestionService
from atlas.documents.schemas import (
    DocumentCreate,
    DocumentListResponse,
    DocumentResponse,
)
from atlas.documents.service import DocumentService
from atlas.documents.validator import DocumentValidationError

router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)

document_service = DocumentService()
ingestion_service = DocumentIngestionService()


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_document(
    payload: DocumentCreate,
    session: AsyncSession = Depends(get_db),
):
    document = await document_service.create_document(
        session=session,
        filename=payload.filename,
        file_type=payload.file_type,
        checksum=payload.checksum,
        storage_path=payload.storage_path,
    )

    return document


@router.get(
    "",
    response_model=DocumentListResponse,
)
async def list_documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
):
    documents = await document_service.list_documents(
        session=session,
        limit=limit,
        offset=offset,
    )

    total = await document_service.count_documents(session)

    return DocumentListResponse(
        items=documents,
        limit=limit,
        offset=offset,
        total=total,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
async def get_document(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
):
    document = await document_service.get_document(
        session=session,
        document_id=document_id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    return document


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    try:
        document = await ingestion_service.ingest(
            session=session,
            source=file.file,
            filename=file.filename,
        )

        return document

    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    finally:
        await file.close()
