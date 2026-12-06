"""007 T016 (Q1): pipeline rows, the job detail and the summary show the application's outcome."""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from tests.api.search.test_pipeline_api import Env, add_job, env  # noqa: F401

from climb.search.application.interviews import read_interview
from climb.search.infra.interviews_repo import InterviewsRepo
from climb.search.infra.repos import JobsRepo


async def set_outcome(env: Env, job_id: object, outcome: str, on: date) -> None:  # noqa: F811
    async with env.sessions() as session:
        await session.execute(
            text("UPDATE app.jobs SET outcome = :o, outcome_on = :d WHERE id = :i"),
            {"o": outcome, "d": on, "i": job_id},
        )
        await session.commit()


async def test_Q1_the_pipeline_row_and_the_detail_carry_the_outcome(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")
    await set_outcome(env, job_id, "rejected", date(2026, 11, 5))

    page = (await env.client.get("/api/v1/jobs", params={"list": "pipeline"})).json()
    detail = (await env.client.get(f"/api/v1/jobs/{job_id}")).json()

    (row,) = page["items"]
    assert (row["outcome"], row["outcome_on"]) == ("rejected", "2026-11-05")
    assert row["interview"] == {"state": "rejected", "round": None}
    assert (detail["outcome"], detail["outcome_on"]) == ("rejected", "2026-11-05")


async def test_Q1_a_job_with_no_outcome_has_none(env: Env) -> None:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer", state="applied")

    detail = (await env.client.get(f"/api/v1/jobs/{job_id}")).json()

    assert (detail["outcome"], detail["outcome_on"]) == (None, None)


async def test_Q1_the_interview_status_and_the_summary_count_an_outcome_once(env: Env) -> None:  # noqa: F811
    done = await add_job(env, "Done", state="applied")
    await add_job(env, "Open", state="applied")
    await set_outcome(env, done, "offer", date(2026, 11, 5))

    async with env.sessions() as session:
        view = await read_interview(JobsRepo(session), InterviewsRepo(session), done)
        counts = await InterviewsRepo(session).status_counts()

    assert (view.status.state, view.status.round) == ("offer", None)
    assert (counts["offer"], counts["applied"]) == (1, 1)
