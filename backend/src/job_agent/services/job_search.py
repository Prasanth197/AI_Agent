"""User-scoped public board discovery, normalization, deduplication, and persistence."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_agent.integrations.job_boards import BoardConfig, JobBoardError, PublicJobBoardClient
from job_agent.models.jobs import Job, JobSource
from job_agent.schemas.jobs import JobSearchRequest, SourceSearchError

MAX_SOURCES_PER_SEARCH = 20
MAX_JOBS_PER_SOURCE = 500


class JobSearchService:
    """Searches explicitly configured ATS boards; query filtering happens locally."""

    def __init__(self, provider_client: PublicJobBoardClient | None = None) -> None:
        self.provider_client = provider_client or PublicJobBoardClient()

    async def search(
        self, db: Session, user_id: UUID, request: JobSearchRequest
    ) -> tuple[list[Job], int, list[SourceSearchError]]:
        statement = select(JobSource).where(JobSource.user_id == user_id, JobSource.enabled.is_(True))
        if request.source_ids is not None:
            statement = statement.where(JobSource.id.in_(request.source_ids))
        sources = list(db.scalars(statement.order_by(JobSource.created_at).limit(MAX_SOURCES_PER_SEARCH)))

        if request.source_ids is not None and len(sources) != len(set(request.source_ids)):
            raise ValueError("One or more selected job sources do not belong to your account")

        semaphore = asyncio.Semaphore(3)

        async def fetch(source: JobSource):
            async with semaphore:
                try:
                    board = BoardConfig(
                        provider=source.provider,
                        board_token=source.board_token,
                        company_name=source.company_name,
                        region=source.region,
                    )
                    return source, await self.provider_client.fetch(board), None
                except JobBoardError:
                    return source, [], "The provider could not be reached or returned invalid data"

        fetched = await asyncio.gather(*(fetch(source) for source in sources))
        now = datetime.now(timezone.utc)
        scanned = 0
        source_errors: list[SourceSearchError] = []
        matching: list[Job] = []
        query_terms = (request.query or "").casefold().split()
        location_filter = (request.location or "").casefold().strip()

        for source, discovered, error in fetched:
            if error:
                source_errors.append(
                    SourceSearchError(
                        source_id=source.id,
                        company_name=source.company_name,
                        provider=source.provider,
                        message=error,
                    )
                )
                continue
            scanned += len(discovered)
            for normalized in discovered[:MAX_JOBS_PER_SOURCE]:
                statement = select(Job).where(
                    Job.user_id == user_id,
                    Job.provider == source.provider,
                    Job.source_job_id == normalized.external_id,
                )
                job = db.scalar(statement)
                if job is None:
                    job = Job(
                        user_id=user_id,
                        source_id=source.id,
                        provider=source.provider,
                        source_job_id=normalized.external_id,
                        company_name=normalized.company_name,
                        title=normalized.title,
                        job_url=normalized.job_url,
                    )
                    db.add(job)
                job.source_id = source.id
                job.company_name = normalized.company_name
                job.title = normalized.title[:300]
                job.location = normalized.location[:500] if normalized.location else None
                job.employment_type = normalized.employment_type[:120] if normalized.employment_type else None
                job.salary_min = normalized.salary_min
                job.salary_max = normalized.salary_max
                job.salary_currency = normalized.salary_currency[:12] if normalized.salary_currency else None
                job.description = normalized.description[:100_000] if normalized.description else None
                job.job_url = normalized.job_url
                job.application_url = normalized.application_url
                job.published_at = normalized.published_at
                job.last_seen_at = now
                db.flush()

                haystack = " ".join(
                    (job.title, job.company_name, job.location or "", job.description or "")
                ).casefold()
                if all(term in haystack for term in query_terms) and (
                    not location_filter or location_filter in (job.location or "").casefold()
                ):
                    matching.append(job)

        db.commit()
        matching.sort(key=lambda job: job.last_seen_at, reverse=True)
        return matching[: request.limit], scanned, source_errors
