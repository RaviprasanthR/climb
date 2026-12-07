"""008 T021: GET /connections filters by kind and status, and every kind reminds the same way
(FR-012, FR-015, SC-005; US4 AS1-AS3, AS5). Real PostgreSQL through the app, fake clock."""

from __future__ import annotations

from datetime import timedelta

from tests.api.connections.conftest import Env

POST = {
    "reason": "post",
    "recipient_name": "Priya Rao",
    "source_link": "https://www.linkedin.com/posts/p-1",
    "sent_on": "2026-12-02",
}
POSTING = {
    "reason": "posting",
    "recipient_name": "Sam Lee",
    "source_link": "https://careers.globex.example/42",
    "source_title": "Backend Engineer",
    "source_company": "Globex",
    "sent_on": "2026-12-01",
}


async def record_all(env: Env) -> dict[str, str]:
    listed = await env.record(env.job_id, f"contact:{env.contact_id}")
    post = (await env.client.post("/api/v1/connections", json=POST)).json()["id"]
    posting = (await env.client.post("/api/v1/connections", json=POSTING)).json()["id"]
    return {"job": str(listed), "post": post, "posting": posting}


async def test_FR015_the_list_has_every_kind_newest_first(env: Env) -> None:
    ids = await record_all(env)
    body = (await env.client.get("/api/v1/connections")).json()
    assert [c["id"] for c in body] == [
        ids["post"],
        ids["posting"],
        ids["job"],
    ]  # 12-02, then 12-01 newest recorded first
    assert {c["reason"] for c in body} == {"job", "post", "posting"}


async def test_FR015_the_kind_filter_narrows_the_list(env: Env) -> None:
    ids = await record_all(env)
    for kind in ("job", "post", "posting"):
        found = (await env.client.get(f"/api/v1/connections?kind={kind}")).json()
        assert [c["id"] for c in found] == [ids[kind]]
    both = (await env.client.get("/api/v1/connections?kind=post&status=accepted")).json()
    assert both == []
    assert (await env.client.get("/api/v1/connections?kind=other")).status_code == 422


async def test_SC005_US4_AS3_the_waiting_notice_comes_after_seven_days_for_every_kind(
    env: Env,
) -> None:
    await record_all(env)  # sent 12-01 (job, posting) and 12-02 (post); the clock is 12-03
    assert [n["kind"] for n in await env.notices()] == []
    env.clock.advance(timedelta(days=6))  # 12-09: 12-01 is 8 days ago, 12-02 is 7
    waiting = await env.notices()
    assert [n["kind"] for n in waiting] == ["waiting", "waiting"]
    assert {n["connection"]["reason"] for n in waiting} == {"job", "posting"}
    env.clock.advance(timedelta(days=1))
    assert len(await env.notices()) == 3  # the post one is now 8 days old too


async def test_US4_AS5_an_accepted_request_without_a_job_asks_again_after_seven_days(
    env: Env,
) -> None:
    made = (await env.client.post("/api/v1/connections", json=POST)).json()["id"]
    await env.client.post(f"/api/v1/connections/{made}/status", json={"status": "accepted"})
    first = await env.notices()
    assert [n["kind"] for n in first] == ["accepted"]
    assert first[0]["connection"]["source"]["link"] == POST["source_link"]
    await env.client.post(f"/api/v1/connections/{made}/notice-answered", json={"kind": "accepted"})
    assert await env.notices() == []
    env.clock.advance(timedelta(days=8))
    assert [n["kind"] for n in await env.notices()] == ["accepted_stale"]


async def test_US3_AS5_marked_messaged_it_is_closed_for_notices(env: Env) -> None:
    made = (await env.client.post("/api/v1/connections", json=POST)).json()["id"]
    url = f"/api/v1/connections/{made}/status"
    await env.client.post(url, json={"status": "accepted"})
    done = await env.client.post(url, json={"status": "messaged"})
    assert (done.json()["status"], done.json()["messaged_on"]) == ("messaged", "2026-12-03")
    assert await env.notices() == []
