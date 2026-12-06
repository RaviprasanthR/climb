"""007 T017 (Q1): the person sets or clears how an application ended, by hand."""

from __future__ import annotations

from datetime import date

from tests.api.search.test_pipeline_api import NOW, Env, add_job, env  # noqa: F401

URL = "/api/v1/jobs/{}/outcome"


async def test_Q1_putting_an_outcome_dates_it_today_and_keeps_the_job_in_the_pipeline(
    env: Env,  # noqa: F811
) -> None:
    job_id = await add_job(env, "Backend Engineer", state="applied")

    response = await env.client.put(URL.format(job_id), json={"outcome": "rejected"})

    assert response.status_code == 200
    body = response.json()
    assert (body["state"], body["outcome"], body["outcome_on"]) == (
        "applied",
        "rejected",
        NOW.date().isoformat(),
    )
    assert body["interview"] is None  # the pipeline list carries the status, not the detail
    page = (await env.client.get("/api/v1/jobs", params={"list": "pipeline"})).json()
    assert page["items"][0]["interview"] == {"state": "rejected", "round": None}


async def test_Q1_an_outcome_can_be_dated_and_changed(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")
    await env.client.put(URL.format(job_id), json={"outcome": "offer", "outcome_on": "2026-11-02"})

    changed = await env.client.put(URL.format(job_id), json={"outcome": "closed"})

    assert (changed.json()["outcome"], changed.json()["outcome_on"]) == ("closed", "2026-11-06")


async def test_Q1_a_future_date_is_refused(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")

    response = await env.client.put(
        URL.format(job_id), json={"outcome": "offer", "outcome_on": date(2026, 12, 1).isoformat()}
    )

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "outcome_on"


async def test_Q1_a_job_outside_the_pipeline_cannot_have_one(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer")

    response = await env.client.put(URL.format(job_id), json={"outcome": "rejected"})

    assert response.status_code == 409
    assert response.json()["reason"] == "not_in_pipeline"


async def test_Q1_an_unknown_outcome_is_refused(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")

    assert (
        await env.client.put(URL.format(job_id), json={"outcome": "ghosted"})
    ).status_code == 422


async def test_Q1_deleting_clears_the_outcome_and_only_when_there_is_one(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")
    none_yet = await env.client.delete(URL.format(job_id))
    await env.client.put(URL.format(job_id), json={"outcome": "rejected"})

    cleared = await env.client.delete(URL.format(job_id))

    assert (none_yet.status_code, none_yet.json()["reason"]) == (409, "no_outcome")
    assert cleared.status_code == 200
    assert (cleared.json()["outcome"], cleared.json()["outcome_on"]) == (None, None)


async def test_Q1_taking_back_the_applied_mark_drops_the_outcome(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")
    await env.client.put(URL.format(job_id), json={"outcome": "rejected"})

    undone = await env.client.delete(f"/api/v1/jobs/{job_id}/applied")

    assert (undone.json()["state"], undone.json()["outcome"]) == ("explore", None)


async def test_Q1_a_missing_job_is_not_found(env: Env) -> None:  # noqa: F811
    response = await env.client.put(
        URL.format("00000000-0000-0000-0000-000000000000"), json={"outcome": "rejected"}
    )

    assert response.status_code == 404
