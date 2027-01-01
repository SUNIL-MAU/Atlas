import asyncio
import logging

from atlas.config import settings
from atlas.db.repositories.processing import ProcessingJobRepository
from atlas.db.session import AsyncSessionFactory
from atlas.documents.processing_service import (
    LostJobOwnershipError,
    ProcessingService,
)

logger = logging.getLogger(__name__)


class DocumentProcessingWorker:
    def __init__(
        self,
        poll_interval_seconds: float = 2.0,
        timeout_seconds: int = settings.processing_job_timeout_seconds,
        recovery_batch_size: int = settings.processing_recovery_batch_size,
        retry_batch_size: int = settings.processing_retry_batch_size,
    ) -> None:
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be greater than zero")

        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")

        if recovery_batch_size <= 0:
            raise ValueError("recovery_batch_size must be greater than zero")

        if retry_batch_size <= 0:
            raise ValueError("retry_batch_size must be greater than zero")

        self.poll_interval_seconds = poll_interval_seconds
        self.timeout_seconds = timeout_seconds
        self.recovery_batch_size = recovery_batch_size
        self.retry_batch_size = retry_batch_size

        self.job_repository = ProcessingJobRepository()
        self.processing_service = ProcessingService()

    async def run_once(self) -> bool:
        job_id = None
        claim_token = None

        async with AsyncSessionFactory() as session:
            async with session.begin():
                # Step 1: Recover jobs abandoned by crashed workers.
                recovered_jobs = await self.job_repository.recover_stale_jobs(
                    session=session,
                    timeout_seconds=self.timeout_seconds,
                    batch_size=self.recovery_batch_size,
                )

                if recovered_jobs:
                    logger.warning(
                        "Recovered %d stale processing job(s): %s",
                        len(recovered_jobs),
                        [str(job.id) for job in recovered_jobs],
                    )

                # Step 2: Schedule retries for recovered jobs.
                for job in recovered_jobs:
                    await self.job_repository.schedule_retry(
                        session=session,
                        job=job,
                        max_attempts=settings.processing_max_attempts,
                        base_delay_seconds=(settings.processing_retry_base_delay_seconds),
                        max_delay_seconds=(settings.processing_retry_max_delay_seconds),
                    )

                # Step 3: Dispatch retries whose scheduled time has arrived.
                new_retry_jobs = await self.job_repository.schedule_due_retries(
                    session=session,
                    max_attempts=settings.processing_max_attempts,
                    batch_size=self.retry_batch_size,
                )

                if new_retry_jobs:
                    logger.info(
                        "Dispatched %d retry job(s): %s",
                        len(new_retry_jobs),
                        [str(job.id) for job in new_retry_jobs],
                    )

                # Step 4: Claim the next available queued job.
                job = await self.job_repository.claim_next_queued(session)

                if job is not None:
                    job_id = job.id
                    claim_token = job.claim_token

                    if claim_token is None:
                        raise RuntimeError(f"Claimed job {job_id} has no ownership token")

        # The transaction has committed here.
        # Never hold database row locks while parsing documents.

        if job_id is None:
            return False

        logger.info(
            "Claimed processing job: %s (claim token: %s)",
            job_id,
            claim_token,
        )

        try:
            async with AsyncSessionFactory() as session:
                result = await self.processing_service.process_claimed_job(
                    session=session,
                    job_id=job_id,
                    claim_token=claim_token,
                )

        except LostJobOwnershipError:
            logger.info(
                "Worker lost ownership of processing job %s. Discarding stale execution.",
                job_id,
            )
            return True

        logger.info(
            "Processing job %s finished with status: %s",
            job_id,
            result.status,
        )

        return True

    async def run_forever(self) -> None:
        logger.info("Document processing worker started")

        while True:
            try:
                job_claimed = await self.run_once()

                if not job_claimed:
                    await asyncio.sleep(self.poll_interval_seconds)

            except asyncio.CancelledError:
                logger.info("Document processing worker stopped")
                raise

            except Exception:
                logger.exception("Unexpected worker execution error")
                await asyncio.sleep(self.poll_interval_seconds)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    worker = DocumentProcessingWorker()
    await worker.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
