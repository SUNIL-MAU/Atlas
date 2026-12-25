import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.models.processing import DocumentProcessingJob


class ProcessingJobRepository:
    async def create(
        self,
        session: AsyncSession,
        document_version_id: uuid.UUID,
        attempt_number: int = 1,
    ) -> DocumentProcessingJob:

        job = DocumentProcessingJob(
            document_version_id=document_version_id,
            attempt_number=attempt_number,
            status="queued",
        )

        session.add(job)

        await session.flush()
        await session.refresh(job)

        return job

    async def update(
        self,
        session: AsyncSession,
        job: DocumentProcessingJob,
    ) -> DocumentProcessingJob:
        await session.flush()
        await session.refresh(job)
        return job

    async def get_by_id(
        self,
        session: AsyncSession,
        job_id: uuid.UUID,
    ) -> DocumentProcessingJob | None:

        result = await session.execute(
            select(DocumentProcessingJob).where(DocumentProcessingJob.id == job_id)
        )

        return result.scalar_one_or_none()

    async def get_latest_for_version(
        self,
        session: AsyncSession,
        document_version_id: uuid.UUID,
    ) -> DocumentProcessingJob | None:

        result = await session.execute(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.document_version_id == document_version_id)
            .order_by(DocumentProcessingJob.attempt_number.desc())
            .limit(1)
        )

        return result.scalar_one_or_none()
