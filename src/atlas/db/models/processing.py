import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atlas.db.base import Base

if TYPE_CHECKING:
    from atlas.db.models.document import DocumentVersion

PROCESSING_STATUSES = (
    "queued",
    "processing",
    "succeeded",
    "succeeded_with_warnings",
    "needs_ocr",
    "failed",
    "retrying",
    "cancelled",
    "timed_out",
)


class DocumentProcessingJob(Base):
    __tablename__ = "document_processing_jobs"

    __table_args__ = (
        CheckConstraint(
            "status IN ("
            "'queued', "
            "'processing', "
            "'succeeded', "
            "'succeeded_with_warnings', "
            "'needs_ocr', "
            "'failed', "
            "'retrying', "
            "'cancelled', "
            "'timed_out'"
            ")",
            name="valid_processing_status",
        ),
        CheckConstraint(
            "attempt_number >= 1",
            name="positive_attempt_number",
        ),
        CheckConstraint(
            "extracted_char_count >= 0",
            name="nonnegative_extracted_char_count",
        ),
        UniqueConstraint(
            "document_version_id",
            "attempt_number",
            name="uq_processing_version_attempt",
        ),
        Index(
            "ix_processing_jobs_status_created_at",
            "status",
            "created_at",
        ),
        Index(
            "ix_processing_jobs_status_next_retry_at",
            "status",
            "next_retry_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "document_versions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="queued",
        server_default="queued",
    )

    claim_token: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    parser_name: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    parser_version: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    extracted_char_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    document_version: Mapped["DocumentVersion"] = relationship(
        "DocumentVersion",
        back_populates="processing_jobs",
    )

    extracted_blocks: Mapped[list["ExtractedBlock"]] = relationship(
        back_populates="processing_job",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ExtractedBlock.block_index",
    )


class ExtractedBlock(Base):
    __tablename__ = "extracted_blocks"

    __table_args__ = (
        CheckConstraint(
            "block_type IN ('paragraph', 'table')",
            name="valid_block_type",
        ),
        CheckConstraint(
            "block_index >= 0",
            name="nonnegative_block_index",
        ),
        CheckConstraint(
            "page_number IS NULL OR page_number >= 1",
            name="valid_page_number",
        ),
        CheckConstraint(
            "length(trim(text)) > 0",
            name="nonempty_extracted_block_text",
        ),
        UniqueConstraint(
            "processing_job_id",
            "block_index",
            name="uq_extracted_block_job_index",
        ),
        Index(
            "ix_extracted_blocks_job_page",
            "processing_job_id",
            "page_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    processing_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "document_processing_jobs.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    block_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    block_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    processing_job: Mapped["DocumentProcessingJob"] = relationship(
        back_populates="extracted_blocks",
    )
