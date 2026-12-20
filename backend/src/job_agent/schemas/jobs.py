"""Public job source and discovered job API contracts."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

JobProvider = Literal["greenhouse", "lever"]


class JobSourceCreate(BaseModel):
    provider: JobProvider
    board_token: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    company_name: str = Field(min_length=1, max_length=200)
    region: Literal["global", "eu"] = "global"


class JobSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider: str
    board_token: str
    company_name: str
    region: str
    enabled: bool


class JobSearchRequest(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    source_ids: list[UUID] | None = Field(default=None, max_length=10)
    limit: int = Field(default=50, ge=1, le=100)


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider: str
    source_job_id: str
    company_name: str
    title: str
    location: str | None
    employment_type: str | None
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None
    description: str | None
    job_url: str
    application_url: str | None
    published_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime


class SourceSearchError(BaseModel):
    source_id: UUID
    company_name: str
    provider: str
    message: str


class JobSearchResponse(BaseModel):
    scanned: int
    matched: int
    source_errors: list[SourceSearchError]
    jobs: list[JobResponse]
