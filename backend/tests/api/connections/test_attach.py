"""008 T031: POST /connections/{id}/attach puts a request without a job on a listed job, with
Undo (US6 AS1-AS3, FR-017, research R9). Real PostgreSQL through the app, synthetic data."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

import httpx
from tests.api.connections.conftest import Env

from climb.search.infra.models import JobRow

POSTING = {
    "reason": "posting",
    "recipient_name": "Dana Fernandes",
    "source_link": "https://careers.globex.example/42",
    "source_title": "Backend Engineer",
    "source_company": "Acme",
    "sent_on": "2026-12-01",
}
MISSING = "00000000-0000-0000-0000-000000000000"


async def made(env: Env, **over: object) -> dict[str, Any]:
    response = await env.client.post("/api/v1/connections", json=POSTING | over)
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


async def attach(env: Env, request_id: object, job_id: object) -> httpx.Response:
    return await env.client.post(
        f"/api/v1/connections/{request_id}/attach", json={"job_ref": f"job:{job_id}"}
    )


async def job_state(env: Env, job_id: UUID) -> str:
    async with env.sessions() as session:
        return (await session.get_one(JobRow, job_id, populate_existing=True)).state


async def test_US6_AS1_the_request_belongs_to_the_job_and_shows_on_its_page(env: Env) -> None:
    request = await made(env)
    response = await attach(env, request["id"], env.job_id)
    assert response.status_code == 200
    body = response.json()
    assert (body["reason"], body["job"]["ref"], body["source"]) == (
        "job",
        f"job:{env.job_id}",
        None,
    )
    assert (body["sent_on"], body["status"], body["contact_name"]) == (
        "2026-12-01",
        "pending",
        "Dana Fernandes",
    )
    on_job = (await env.client.get(f"/api/v1/jobs/{env.job_id}/connections")).json()
    assert [c["id"] for c in on_job] == [request["id"]]
    assert await job_state(env, env.job_id) == "inquired"  # 005 FR-004


async def test_US6_AS1_a_job_already_in_the_pipeline_keeps_its_state(env: Env) -> None:
    async with env.sessions() as session:
        job = await session.get_one(JobRow, env.job_id)
        job.state, job.applied_on = "applied", date(2026, 12, 2)
        await session.commit()
    request = await made(env)
    assert (await attach(env, request["id"], env.job_id)).status_code == 200
    assert await job_state(env, env.job_id) == "applied"


async def test_US6_AS2_a_job_with_an_open_request_to_that_person_refuses(env: Env) -> None:
    listed = await env.record(env.job_id, f"contact:{env.contact_id}")  # Dana Fernandes
    request = await made(env)
    refused = await attach(env, request["id"], env.job_id)
    assert (refused.status_code, refused.json()["reason"]) == (409, "already_recorded")
    assert refused.json()["id"] == str(listed)
    # nothing changed: it is still a request for a posting
    still = (await env.client.get("/api/v1/connections?kind=posting")).json()
    assert [c["id"] for c in still] == [request["id"]]


async def test_US6_a_listed_request_cannot_be_attached_and_unknown_ones_are_404(env: Env) -> None:
    listed = await env.record(env.job_id, f"contact:{env.contact_id}")
    again = await attach(env, listed, env.other_job_id)
    assert (again.status_code, again.json()["reason"]) == (409, "not_outside")
    request = await made(env)
    assert (await attach(env, request["id"], MISSING)).status_code == 404
    assert (await attach(env, MISSING, env.job_id)).status_code == 404


async def test_US6_AS3_undo_returns_it_to_its_posting_and_restores_the_job(env: Env) -> None:
    request = await made(env)
    await attach(env, request["id"], env.job_id)
    undone = await env.client.post(f"/api/v1/connections/{request['id']}/undo")
    assert undone.status_code == 200
    body = undone.json()
    assert (body["reason"], body["job"], body["source"]["title"]) == (
        "posting",
        None,
        "Backend Engineer",
    )
    assert body["source"]["link"] == POSTING["source_link"]
    assert await job_state(env, env.job_id) == "explore"
    assert (await env.client.get(f"/api/v1/jobs/{env.job_id}/connections")).json() == []


async def test_US6_AS3_the_request_keeps_its_status_and_date_through_attaching(env: Env) -> None:
    request = await made(env)
    await env.client.post(
        f"/api/v1/connections/{request['id']}/status", json={"status": "accepted"}
    )
    body = (await attach(env, request["id"], env.job_id)).json()
    assert (body["status"], body["accepted_on"], body["sent_on"]) == (
        "accepted",
        "2026-12-03",
        "2026-12-01",
    )
