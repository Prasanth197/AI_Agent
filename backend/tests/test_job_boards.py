import asyncio

import httpx

from job_agent.integrations.job_boards import (
    BoardConfig,
    PublicJobBoardClient,
    normalize_greenhouse_job,
    normalize_lever_job,
)


def test_normalizes_greenhouse_job_and_strips_description_markup() -> None:
    job = normalize_greenhouse_job(
        {
            "id": 123,
            "title": "Backend Engineer",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
            "location": {"name": "Remote, US"},
            "content": "<p>Build reliable <b>services</b>.</p>",
            "first_published": "2026-10-10T10:00:00Z",
        },
        "Acme",
    )

    assert job is not None
    assert job.external_id == "123"
    assert job.location == "Remote, US"
    assert job.description == "Build reliable services."
    assert job.job_url.startswith("https://")


def test_rejects_non_http_job_links() -> None:
    job = normalize_lever_job(
        {"id": "abc", "text": "Engineer", "hostedUrl": "javascript:alert(1)"}, "Acme"
    )

    assert job is None


def test_greenhouse_fetch_uses_only_public_board_api() -> None:
    async def scenario() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.host == "boards-api.greenhouse.io"
            assert request.url.path.endswith("/v1/boards/acme/jobs")
            assert request.url.params["content"] == "true"
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 1,
                            "title": "Engineer",
                            "absolute_url": "https://jobs.acme.example/1",
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            jobs = await PublicJobBoardClient(client).fetch(
                BoardConfig("greenhouse", "acme", "Acme")
            )
        assert len(jobs) == 1
        assert jobs[0].title == "Engineer"

    asyncio.run(scenario())


def test_lever_fetch_uses_eu_endpoint_and_json_mode() -> None:
    async def scenario() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.host == "api.eu.lever.co"
            assert request.url.path == "/v0/postings/acme"
            assert request.url.params["mode"] == "json"
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "abc",
                        "text": "Data Engineer",
                        "hostedUrl": "https://jobs.eu.lever.co/acme/abc",
                        "categories": {"location": "Dublin", "commitment": "Full-time"},
                        "salaryRange": {"currency": "EUR", "min": 50000, "max": 80000},
                        "descriptionPlain": "Build data systems",
                    }
                ],
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            jobs = await PublicJobBoardClient(client).fetch(
                BoardConfig("lever", "acme", "Acme", "eu")
            )
        assert len(jobs) == 1
        assert jobs[0].salary_currency == "EUR"
        assert jobs[0].employment_type == "Full-time"

    asyncio.run(scenario())
