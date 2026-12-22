import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.session import get_db
from atlas.documents.schemas import (
    DocumentCreate,
    DocumentListResponse,
    DocumentResponse,
)
from atlas.documents.service import DocumentService

router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)

document_service = DocumentService()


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
