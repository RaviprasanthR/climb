"""007 T018 (FR-009..FR-011, US2-AS1..4, Q5): an email's update changes the job it is about.
Real PostgreSQL, synthetic data only."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.search.application.updates import JobUpdate, UpdateOutcome, apply_update
from climb.search.infra.models import InterviewRoundRow, JobRow
from climb.search.infra.repos import JobsRepo
from climb.search.infra.updates_store import SqlUpdatesStore

NOW = datetime(2026, 11, 28, 9, tzinfo=UTC)
SENT = date(2026, 11, 27)
INTERVIEW_AT = datetime(2026, 12, 3, 10, tzinfo=UTC)


async def add_job(
    session: AsyncSession,
    title: str = "Backend Engineer",
    *,
    company: str = "Initech",
    state: str = "applied",
) -> UUID:
    job = await JobsRepo(session).add(
        company_name=company,
        title=title,
        first_seen_at=NOW,
        last_seen_at=NOW,
        description="d",
        state=state,
        applied_on=date(2026, 11, 10) if state == "applied" else None,
    )
    await session.flush()
    return job.id


def email(event: str, **over: object) -> JobUpdate:
    fields: dict[str, object] = {
        "event": event,
        "company": "Initech",
        "role": "Backend Engineer",
        "sent_on": SENT,
    }
    fields.update(over)
    return JobUpdate(**fields)  # type: ignore[arg-type]


async def run(session: AsyncSession, update: JobUpdate) -> UpdateOutcome:
    return await apply_update(SqlUpdatesStore(session), update, NOW)


async def job(session: AsyncSession, job_id: UUID) -> JobRow:
    return await session.get_one(JobRow, job_id, populate_existing=True)


async def rounds(session: AsyncSession, job_id: UUID) -> list[InterviewRoundRow]:
    return list(
        await session.scalars(
            select(InterviewRoundRow)
            .where(InterviewRoundRow.job_id == job_id)
            .order_by(InterviewRoundRow.number)
            .execution_options(populate_existing=True)
        )
    )


async def test_US2_AS1_a_rejection_sets_the_outcome_dated_by_the_email_and_fails_the_round(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))

        result = await run(session, email("rejected"))

        row = await job(session, job_id)
        assert (row.outcome, row.outcome_on, row.state) == ("rejected", SENT, "applied")
        assert [r.state for r in await rounds(session, job_id)] == ["failed"]
        assert result.change == "outcome_set"
        assert result.before["outcome"] is None
        assert result.after["outcome"] == "rejected"
        assert [r["state"] for r in result.before["rounds"]] == ["scheduled"]
        assert [r["state"] for r in result.after["rounds"]] == ["failed"]


async def test_US2_AS2_an_interview_email_adds_a_scheduled_round_with_its_time_and_reading(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)

        result = await apply_update(
            SqlUpdatesStore(session),
            email("interview", interview_at=INTERVIEW_AT),
            NOW,
            reading_id=None,
        )

        (added,) = await rounds(session, job_id)
        assert (added.number, added.kind, added.state, added.scheduled_at) == (
            1,
            "other",
            "scheduled",
            INTERVIEW_AT,
        )
        assert result.change == "round_added"
        assert result.after["added_rounds"] == [str(added.id)]


async def test_US2_AS3_round_cleared_clears_the_open_round_and_adds_the_next(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))

        result = await run(session, email("round_cleared"))

        assert [(r.number, r.state) for r in await rounds(session, job_id)] == [
            (1, "cleared"),
            (2, "scheduled"),
        ]
        assert result.change == "round_added"


async def test_FR011_an_offer_clears_the_open_round_and_sets_the_outcome(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview"))

        await run(session, email("offer"))

        assert (await job(session, job_id)).outcome == "offer"
        assert [r.state for r in await rounds(session, job_id)] == ["cleared"]


async def test_FR011_closed_sets_the_outcome_and_leaves_the_rounds(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview"))

        await run(session, email("closed"))

        assert (await job(session, job_id)).outcome == "closed"
        assert [r.state for r in await rounds(session, job_id)] == ["scheduled"]


@pytest.mark.parametrize("event", ["under_review", "assessment"])
async def test_FR011_a_step_is_recorded_and_changes_nothing(
    sessions: async_sessionmaker[AsyncSession], event: str
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)

        result = await run(session, email(event))

        row = await job(session, job_id)
        assert (result.change, result.job_id, row.outcome, row.state) == (
            "recorded",
            job_id,
            None,
            "applied",
        )
        assert await rounds(session, job_id) == []


async def test_FR010_a_similar_title_matches_and_another_company_does_not(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session, "Backend Engineer - Platform")
        await add_job(session, "Backend Engineer", company="Hooli")

        result = await run(session, email("under_review"))

        assert result.job_id == job_id


async def test_FR010_with_no_role_the_only_open_pipeline_job_at_the_company_matches(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await add_job(session, "Data Engineer", company="Hooli")

        result = await run(session, email("interview", role=None))

        assert result.job_id == job_id


async def test_FR010_two_matches_wait_and_change_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        first = await add_job(session)
        second = await add_job(session, "Backend Engineer II")

        result = await run(session, email("rejected", role=None))

        assert (result.change, result.reason, result.job_id) == ("waiting", "two_jobs", None)
        assert {c[0] for c in result.candidates} == {first, second}
        assert (await job(session, first)).outcome is None


async def test_FR010_no_company_waits(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        result = await run(session, email("interview", company=None))

        assert (result.change, result.reason) == ("waiting", "no_company")


async def test_FR010_no_job_waits_for_any_event_but_a_rejection(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        result = await run(session, email("interview"))

        assert (result.change, result.reason) == ("waiting", "no_job")


async def test_Q5_a_rejection_for_a_job_never_seen_is_recorded_as_a_new_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        result = await run(session, email("rejected"))

        assert result.change == "created"
        assert result.job_id is not None
        row = await job(session, result.job_id)
        assert (row.company_name, row.title, row.state, row.applied_on) == (
            "Initech",
            "Backend Engineer",
            "applied",
            SENT,
        )
        assert (row.outcome, row.outcome_on) == ("rejected", SENT)


async def test_FR009_an_applied_email_goes_through_the_existing_application_rules(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session, state="explore")

        result = await run(session, email("applied"))

        assert (result.change, result.job_id) == ("moved", job_id)
        row = await job(session, job_id)
        assert (row.state, row.applied_on) == ("applied", SENT)


async def test_SC003_a_job_made_from_a_rejection_with_no_role_takes_the_role_that_follows(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        first = await run(session, email("rejected", role=None))
        applied = await run(session, email("applied"))
        interview = await run(session, email("interview", interview_at=INTERVIEW_AT))

        assert first.change == "created"
        assert (applied.change, applied.job_id) == ("matched", first.job_id)
        assert (interview.reason, interview.candidates[0][0]) == ("closed_job", first.job_id)
        assert first.job_id is not None
        assert (await job(session, first.job_id)).title == "Backend Engineer"
