"""Adapters for officially documented public Greenhouse and Lever job feeds."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import httpx


class JobBoardError(RuntimeError):
    """A public job board could not be queried or returned invalid data."""


@dataclass(frozen=True)
class BoardConfig:
    provider: str
    board_token: str
    company_name: str
    region: str = "global"


@dataclass(frozen=True)
class DiscoveredJob:
    external_id: str
    title: str
    company_name: str
    location: str | None
    employment_type: str | None
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None
    description: str | None
    job_url: str
    application_url: str | None
    published_at: datetime | None


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())


def _plain_text(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    parser = _PlainText()
    parser.feed(value)
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    text = re.sub(r"\s+([,.!?;:)])", r"\1", text)
    return text or None


def _date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _safe_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
            return None
        return urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, parsed.fragment))
    except ValueError:
        return None


def normalize_greenhouse_job(raw: dict[str, Any], company_name: str) -> DiscoveredJob | None:
    job_id, title = raw.get("id"), raw.get("title")
    job_url = _safe_url(raw.get("absolute_url"))
    if job_id is None or not isinstance(title, str) or job_url is None:
        return None
    location = raw.get("location")
    location_name = location.get("name") if isinstance(location, dict) else None
    return DiscoveredJob(
        external_id=str(job_id),
        title=title.strip(),
        company_name=company_name,
        location=location_name if isinstance(location_name, str) else None,
        employment_type=None,
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        description=_plain_text(raw.get("content")),
        job_url=job_url,
        application_url=job_url,
        published_at=_date(raw.get("first_published")),
    )


def normalize_lever_job(raw: dict[str, Any], company_name: str) -> DiscoveredJob | None:
    job_id, title = raw.get("id"), raw.get("text")
    hosted_url = _safe_url(raw.get("hostedUrl"))
    if not isinstance(job_id, str) or not isinstance(title, str) or not isinstance(hosted_url, str):
        return None
    categories = raw.get("categories") if isinstance(raw.get("categories"), dict) else {}
    salary = raw.get("salaryRange") if isinstance(raw.get("salaryRange"), dict) else {}
    location = categories.get("location")
    if not location and isinstance(categories.get("allLocations"), list):
        location = ", ".join(str(item) for item in categories["allLocations"])
    return DiscoveredJob(
        external_id=job_id,
        title=title.strip(),
        company_name=company_name,
        location=location if isinstance(location, str) else None,
        employment_type=(
            categories.get("commitment") if isinstance(categories.get("commitment"), str) else None
        ),
        salary_min=_number(salary.get("min")),
        salary_max=_number(salary.get("max")),
        salary_currency=salary.get("currency") if isinstance(salary.get("currency"), str) else None,
        description=_plain_text(raw.get("descriptionPlain") or raw.get("description")),
        job_url=hosted_url,
        application_url=_safe_url(raw.get("applyUrl")) or hosted_url,
        published_at=None,
    )


def _number(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class PublicJobBoardClient:
    """Queries a fixed allowlist of ATS public API hosts; tokens cannot select a host."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def fetch(self, source: BoardConfig) -> list[DiscoveredJob]:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", source.board_token):
            raise JobBoardError("The board token has invalid characters")
        if source.provider == "greenhouse":
            url = f"https://boards-api.greenhouse.io/v1/boards/{quote(source.board_token, safe='')}/jobs"
            base_params = {"content": "true"}
        elif source.provider == "lever":
            host = "api.eu.lever.co" if source.region == "eu" else "api.lever.co"
            url = f"https://{host}/v0/postings/{quote(source.board_token, safe='')}"
            base_params = {"mode": "json", "limit": "100", "skip": "0"}
        else:
            raise JobBoardError("Unsupported job board provider")

        own_client = self._client is None
        client = self._client or httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=5.0),
            headers={"Accept": "application/json", "User-Agent": "AIJobApplicationAgent/0.1"},
            follow_redirects=False,
        )
        try:
            payloads: list[Any] = []
            if source.provider == "greenhouse":
                response = await client.get(url, params=base_params)
                if response.status_code == 429:
                    raise JobBoardError("Provider rate limit reached; try again later")
                response.raise_for_status()
                payloads.append(response.json())
            else:
                for page in range(5):
                    params = {**base_params, "skip": str(page * 100)}
                    response = await client.get(url, params=params)
                    if response.status_code == 429:
                        raise JobBoardError("Provider rate limit reached; try again later")
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, list):
                        raise JobBoardError("Provider response did not contain a job list")
                    payloads.append(payload)
                    if len(payload) < 100:
                        break
        except JobBoardError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise JobBoardError("Provider request failed or returned invalid JSON") from exc
        finally:
            if own_client:
                await client.aclose()

        if source.provider == "greenhouse":
            greenhouse_payload = payloads[0]
            records = greenhouse_payload.get("jobs", []) if isinstance(greenhouse_payload, dict) else None
            normalizer = normalize_greenhouse_job
        else:
            records = [record for page in payloads for record in page]
            normalizer = normalize_lever_job
        if not isinstance(records, list):
            raise JobBoardError("Provider response did not contain a job list")
        normalized = [
            normalizer(item, source.company_name)
            for item in records[:500]
            if isinstance(item, dict)
        ]
        return [job for job in normalized if job is not None]
