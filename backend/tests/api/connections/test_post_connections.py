"""008 T005/T011: POST /connections records a request without a listed job (contracts/rest-api.md;
US1, US2; FR-002..FR-006, FR-008). Synthetic data; nothing is sent."""

from __future__ import annotations

from tests.api.connections.conftest import Env

POST = "https://www.linkedin.com/posts/priya-rao_hiring-123"
POSTING = "https://careers.globex.example/jobs/42"
BODY = {"reason": "post", "recipient_name": "Priya Rao", "source_link": POST}


async def test_US1_post_returns_201_pending_with_source_and_no_job(env: Env) -> None:
    response = await env.client.post("/api/v1/connections", json=BODY | {"note": "Go team"})
    assert response.status_code == 201
    body = response.json()
    assert body["reason"] == "post"
    assert body["status"] == "pending"
    assert body["job"] is None
    assert body["contact"] is None
    assert body["contact_name"] == "Priya Rao"
    assert body["source"] == {"link": POST, "title": None, "company": None}
    assert body["note"] == "Go team"
    assert body["outreach_record_id"] is None
    assert body["undo_until"] is not None
    listed = (await env.client.get("/api/v1/connections")).json()
    assert [c["id"] for c in listed] == [body["id"]]


async def test_US2_posting_needs_title_and_company(env: Env) -> None:
    posting = {"reason": "posting", "recipient_name": "Sam Lee", "source_link": POSTING}
    response = await env.client.post("/api/v1/connections", json=posting)
    assert response.status_code == 422
    assert response.json()["reason"] == "missing_field"
    ok = await env.client.post(
        "/api/v1/connections",
        json=posting | {"source_title": "Backend Engineer", "source_company": "Globex"},
    )
    assert ok.status_code == 201
    assert ok.json()["source"]["title"] == "Backend Engineer"


async def test_FR004_refusals_are_plain(env: Env) -> None:
    async def post(**over: object) -> tuple[int, str]:
        response = await env.client.post("/api/v1/connections", json=BODY | over)
        return response.status_code, response.json()["reason"]

    assert await post(source_link="javascript:alert(1)") == (422, "invalid_link")
    assert await post(source_link="https://x.example/" + "a" * 2000) == (422, "invalid_link")
    assert await post(note="x" * 5001) == (422, "too_long")
    assert await post(recipient_name="") == (422, "missing_field")
    assert await post(sent_on="2026-12-04") == (422, "date_in_future")  # the fake clock is 12-03
    assert await post(reason="job") == (422, "invalid_reason")


async def test_FR005_already_recorded_carries_the_existing_id(env: Env) -> None:
    first = (await env.client.post("/api/v1/connections", json=BODY)).json()
    again = await env.client.post("/api/v1/connections", json=BODY)
    assert again.status_code == 409
    assert (again.json()["reason"], again.json()["id"]) == ("already_recorded", first["id"])


async def test_FR008_undo_removes_a_recording_with_204(env: Env) -> None:
    made = (await env.client.post("/api/v1/connections", json=BODY)).json()
    undone = await env.client.post(f"/api/v1/connections/{made['id']}/undo")
    assert undone.status_code == 204
    assert (await env.client.get("/api/v1/connections")).json() == []


async def test_FR008_undo_after_seven_days_is_expired(env: Env) -> None:
    from datetime import timedelta

    made = (await env.client.post("/api/v1/connections", json=BODY)).json()
    env.clock.advance(timedelta(days=8))
    expired = await env.client.post(f"/api/v1/connections/{made['id']}/undo")
    assert expired.status_code == 409
    assert expired.json()["reason"] == "undo_expired"


async def test_FR016_it_is_not_on_any_job_page(env: Env) -> None:
    await env.client.post("/api/v1/connections", json=BODY)
    on_job = await env.client.get(f"/api/v1/jobs/{env.job_id}/connections")
    assert on_job.json() == []
