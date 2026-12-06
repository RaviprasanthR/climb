"""007 T019 (FR-009, SC-009): the check applies each application email to its job at once, and
keeps a reading with what changed so Undo can put it back. Fake Gmail over the synthetic corpus,
real PostgreSQL."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import select
from tests.fixtures.application_emails import load_applications
from tests.workflow.mail.test_check import Env, env  # noqa: F401 (the mail check fixture)
from tests.workflow.mail.test_check_updates import (  # noqa: F401
    add_case,
    case_named,
    no_http,
    readings,
)

from climb.search.infra.models import InterviewRoundRow, JobRow
from climb.search.infra.repos import JobsRepo

SEARCH = date(2026, 11, 10)


async def applied_job(env: Env, company: str, title: str) -> UUID:  # noqa: F811
    async with env.sessions() as session:
        job = await JobsRepo(session).add(
            company_name=company,
            title=title,
            first_seen_at=env.clock.now(),
            last_seen_at=env.clock.now(),
            description="d",
            state="applied",
            applied_on=SEARCH,
        )
        await session.commit()
        return job.id


async def the_job(env: Env, job_id: UUID) -> JobRow:  # noqa: F811
    async with env.sessions() as session:
        return await session.get_one(JobRow, job_id, populate_existing=True)


async def test_FR009_a_rejection_sets_the_outcome_and_the_reading_keeps_before_and_after(
    env: Env,  # noqa: F811
) -> None:
    job_id = await applied_job(env, "Cyberdyne Analytics", "Engineering Manager")
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)

    await env.check()

    job = await the_job(env, job_id)
    assert (job.outcome, job.outcome_on) == ("rejected", date(2026, 11, 17))  # the email's date
    row = (await readings(env))[case.id]
    assert (row.change, row.job_id, row.reason) == ("outcome_set", job_id, None)
    assert row.before["outcome"] is None
    assert row.after["outcome"] == "rejected"
    assert row.undo_until > env.clock.now()


async def test_FR009_an_interview_email_adds_a_round_that_remembers_its_reading(
    env: Env,  # noqa: F811
) -> None:
    job_id = await applied_job(env, "Tyrell Software", "Android Developer")
    case = case_named(load_applications(), "app-interview-01")
    add_case(env, case)

    await env.check()

    async with env.sessions() as session:
        (round_,) = await session.scalars(
            select(InterviewRoundRow).where(InterviewRoundRow.job_id == job_id)
        )
    row = (await readings(env))[case.id]
    assert (row.change, row.job_id) == ("round_added", job_id)
    assert (round_.state, round_.from_reading_id) == ("scheduled", row.id)
    assert row.after["added_rounds"] == [str(round_.id)]


async def test_FR009_an_email_that_matches_no_job_waits_with_its_reason(
    env: Env,  # noqa: F811
) -> None:
    case = case_named(load_applications(), "app-interview-01")
    add_case(env, case)

    await env.check()

    row = (await readings(env))[case.id]
    assert (row.kind, row.change, row.reason, row.job_id) == ("update", "waiting", "no_job", None)
    async with env.sessions() as session:
        assert list(await session.scalars(select(JobRow))) == []


async def test_FR009_a_rejection_for_a_job_never_seen_is_a_new_job_with_the_outcome(
    env: Env,  # noqa: F811
) -> None:
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)

    await env.check()

    row = (await readings(env))[case.id]
    assert row.change == "created"
    job = await the_job(env, row.job_id)  # type: ignore[arg-type]
    assert (job.company_name, job.state, job.outcome) == (
        "Cyberdyne Analytics",
        "applied",
        "rejected",
    )


async def test_SC009_the_same_email_read_again_changes_nothing(env: Env) -> None:  # noqa: F811
    job_id = await applied_job(env, "Tyrell Software", "Android Developer")
    add_case(env, case_named(load_applications(), "app-interview-01"))
    await env.check()

    await env.check()

    async with env.sessions() as session:
        assert len(list(await session.scalars(select(InterviewRoundRow)))) == 1
    assert (await the_job(env, job_id)).outcome is None
