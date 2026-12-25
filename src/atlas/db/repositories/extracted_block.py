import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atlas.db.models.processing import ExtractedBlock as ExtractedBlockModel
from atlas.documents.parsing.schemas import (
    ExtractedDocument,
)


class ExtractedBlockRepository:
    async def create_many(
        self,
        session: AsyncSession,
        processing_job_id: uuid.UUID,
        extracted_document: ExtractedDocument,
    ) -> list[ExtractedBlockModel]:

        blocks = [
            ExtractedBlockModel(
                processing_job_id=processing_job_id,
                block_type=block.block_type,
                text=block.text,
                block_index=block.block_index,
                page_number=block.page_number,
            )
            for block in extracted_document.blocks
            if block.text.strip()
        ]

        if not blocks:
            return []

        session.add_all(blocks)

        await session.flush()

        return blocks

    async def get_by_processing_job(
        self,
        session: AsyncSession,
        processing_job_id: uuid.UUID,
    ) -> list[ExtractedBlockModel]:

        result = await session.execute(
            select(ExtractedBlockModel)
            .where(ExtractedBlockModel.processing_job_id == processing_job_id)
            .order_by(ExtractedBlockModel.block_index)
        )

        return list(result.scalars().all())
