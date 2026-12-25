import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)

    file_type: Literal["pdf", "docx", "txt"]

    checksum: str = Field(
        pattern=r"^[a-fA-F0-9]{64}$",
        description="SHA-256 checksum of the document",
    )

    storage_path: str = Field(min_length=1)


class DocumentVersionResponse(BaseModel):
    id: uuid.UUID
    file_type: Literal["pdf", "docx", "txt"]
    version_number: int
    checksum: str
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentResponse(BaseModel):
    id: uuid.UUID
    filename: str
    status: str
    created_at: datetime
    updated_at: datetime
    versions: list[DocumentVersionResponse]

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    limit: int
    offset: int
    total: int
