"""008 T027: POST /connections/acceptances/{id}/resolve with ``outside`` records an acceptance
nobody had recorded, for a post or a posting (US5 AS1-AS3, FR-011; contracts/rest-api.md).
Real PostgreSQL through the app, synthetic data."""

from __future__ import annotations

import httpx
from tests.api.connections.conftest import EMAIL_AT, Env

PROFILE = "https://www.linkedin.com/in/sam-lee-1a2b3c"
POST = {"reason": "post", "source_link": "https://www.linkedin.com/posts/sam-hiring"}


async def unmatched(env: Env) -> str:
    await env.send_acceptance("Sam Lee", "m-1", PROFILE)
    [notice] = await env.notices()
    assert (notice["kind"], notice["acceptance"]["outcome"]) == ("acceptance", "unmatched")
    return str(notice["acceptance"]["id"])


async def resolve(env: Env, acceptance: str, body: dict[str, object]) -> httpx.Response:
    return await env.client.post(f"/api/v1/connections/acceptances/{acceptance}/resolve", json=body)


async def test_US5_AS2_recorded_for_a_post_it_is_accepted_on_the_emails_date(env: Env) -> None:
    acceptance = await unmatched(env)
    response = await resolve(env, acceptance, {"outside": POST | {"note": "hiring post"}})
    assert response.status_code == 200
    body = response.json()
    assert (body["reason"], body["status"], body["job"]) == ("post", "accepted", None)
    assert body["accepted_on"] == EMAIL_AT.date().isoformat()
    assert body["contact_name"] == "Sam Lee"  # from the email, not typed again
    assert body["recipient_profile_link"] == PROFILE
    assert body["note"] == "hiring post"
    assert [n["kind"] for n in await env.notices()] == ["accepted"]  # no longer an open email


async def test_US5_AS1_a_posting_needs_title_and_company(env: Env) -> None:
    acceptance = await unmatched(env)
    posting = {"reason": "posting", "source_link": "https://careers.globex.example/42"}
    refused = await resolve(env, acceptance, {"outside": posting})
    assert (refused.status_code, refused.json()["reason"]) == (422, "missing_field")
    ok = await resolve(
        env,
        acceptance,
        {"outside": posting | {"source_title": "Backend Engineer", "source_company": "Globex"}},
    )
    assert ok.status_code == 200
    assert ok.json()["source"]["company"] == "Globex"


async def test_FR011_exactly_one_of_connection_job_or_outside(env: Env) -> None:
    acceptance = await unmatched(env)
    none = await resolve(env, acceptance, {})
    assert (none.status_code, none.json()["reason"]) == (422, "one_of_required")
    two = await resolve(env, acceptance, {"outside": POST, "job_ref": f"job:{env.job_id}"})
    assert (two.status_code, two.json()["reason"]) == (422, "one_of_required")


async def test_FR004_a_bad_link_is_refused_and_the_acceptance_stays_open(env: Env) -> None:
    acceptance = await unmatched(env)
    bad = await resolve(env, acceptance, {"outside": {"reason": "post", "source_link": "nope"}})
    assert (bad.status_code, bad.json()["reason"]) == (422, "invalid_link")
    assert [n["kind"] for n in await env.notices()] == ["acceptance"]


async def test_FR005_an_open_request_for_the_same_person_and_link_is_already_recorded(
    env: Env,
) -> None:
    made = (
        await env.client.post("/api/v1/connections", json=POST | {"recipient_name": "Sam Lee"})
    ).json()
    # Accepted by hand, so the email no longer matches a Pending request and stays unmatched
    await env.client.post(f"/api/v1/connections/{made['id']}/status", json={"status": "accepted"})
    await env.send_acceptance("Sam Lee", "m-3", PROFILE)
    [notice] = [n for n in await env.notices() if n["kind"] == "acceptance"]
    again = await resolve(env, notice["acceptance"]["id"], {"outside": POST})
    assert (again.status_code, again.json()["reason"]) == (409, "already_recorded")
    assert again.json()["id"] == made["id"]


async def test_US5_dismiss_is_never_offered_again(env: Env) -> None:
    acceptance = await unmatched(env)
    dismissed = await env.client.post(f"/api/v1/connections/acceptances/{acceptance}/dismiss")
    assert dismissed.status_code == 204
    assert await env.notices() == []


async def test_US5_undo_returns_it_to_pending_then_removes_it(env: Env) -> None:
    acceptance = await unmatched(env)
    made = (await resolve(env, acceptance, {"outside": POST})).json()
    first = await env.client.post(f"/api/v1/connections/{made['id']}/undo")
    assert (first.status_code, first.json()["status"]) == (200, "pending")
    second = await env.client.post(f"/api/v1/connections/{made['id']}/undo")
    assert second.status_code == 204
