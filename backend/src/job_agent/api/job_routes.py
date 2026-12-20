"""Authenticated job source management and discovery endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from job_agent.core.security import get_current_user
from job_agent.db.session import get_db
from job_agent.models.jobs import Job, JobSource
from job_agent.models.profile import User
from job_agent.schemas.jobs import (
    JobResponse,
    JobSearchRequest,
    JobSearchResponse,
    JobSourceCreate,
    JobSourceResponse,
)
from job_agent.services.job_search import JobSearchService

router = APIRouter(prefix="/api/v1")
MAX_CONFIGURED_SOURCES = 20


@router.post("/job-sources", response_model=JobSourceResponse, status_code=status.HTTP_201_CREATED)
def add_job_source(
    payload: JobSourceCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> JobSource:
    count = db.scalar(select(func.count()).select_from(JobSource).where(JobSource.user_id == user.id)) or 0
    if count >= MAX_CONFIGURED_SOURCES:
        raise HTTPException(status_code=409, detail="The limit of 20 configured job boards was reached")
    source = JobSource(
        user_id=user.id,
        provider=payload.provider,
        board_token=payload.board_token,
        company_name=payload.company_name.strip(),
        region=payload.region,
    )
    db.add(source)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This job board is already configured") from None
    db.refresh(source)
    return source


@router.get("/job-sources", response_model=list[JobSourceResponse])
def list_job_sources(
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]
) -> list[JobSource]:
    return list(
        db.scalars(select(JobSource).where(JobSource.user_id == user.id).order_by(JobSource.company_name))
    )


@router.delete("/job-sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job_source(
    source_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    source = db.scalar(
        select(JobSource).where(JobSource.id == source_id, JobSource.user_id == user.id)
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Job source not found")
    db.delete(source)
    db.commit()


@router.post("/jobs/search", response_model=JobSearchResponse)
async def search_jobs(
    request: JobSearchRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> JobSearchResponse:
    try:
        jobs, scanned, source_errors = await JobSearchService().search(db, user.id, request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JobSearchResponse(
        scanned=scanned,
        matched=len(jobs),
        source_errors=source_errors,
        jobs=[JobResponse.model_validate(job) for job in jobs],
    )


@router.get("/jobs", response_model=list[JobResponse])
def list_jobs(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = 50,
    offset: int = 0,
) -> list[Job]:
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status_code=422, detail="limit must be 1–100 and offset must be non-negative")
    return list(
        db.scalars(
            select(Job)
            .where(Job.user_id == user.id)
            .order_by(Job.last_seen_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
