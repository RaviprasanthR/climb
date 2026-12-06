"""007 T024 (FR-012, SC-004, US3-AS5, US3-AS6): an email never moves a job backwards. A lower step
is recorded with the reason ``earlier_step``; any other email about a job with an outcome waits
with ``closed_job``. Real PostgreSQL, synthetic data only."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.search.test_updates import (
    INTERVIEW_AT,
    NOW,
    add_job,
    email,
    job,
    rounds,
    run,
)

from climb.search.application.updates import UpdateOutcome, apply_update
from climb.search.infra.updates_store import SqlUpdatesStore


class _Known(SqlUpdatesStore):
    """A store that knows the highest step recorded on a job from earlier emails."""

    def __init__(self, session: AsyncSession, rank: int) -> None:
        super().__init__(session)
        self._rank = rank

    async def recorded_rank(self, job_id: UUID) -> int:
        return self._rank


async def test_US3_AS5_an_earlier_step_after_an_interview_is_recorded_and_changes_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))

        result = await run(session, email("under_review"))

        assert (result.change, result.reason, result.job_id) == (
            "recorded",
            "earlier_step",
            job_id,
        )
        assert len(await rounds(session, job_id)) == 1


async def test_FR012_a_step_recorded_by_an_earlier_email_outranks_a_lower_one(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await add_job(session)

        result = await apply_update(_Known(session, 2), email("under_review"), NOW)
        again = await apply_update(_Known(session, 2), email("assessment"), NOW)

        assert (result.change, result.reason) == ("recorded", "earlier_step")
        assert again.reason is None  # the same step again is not an earlier one


async def test_US3_AS6_any_other_email_about_a_job_with_an_outcome_waits_as_closed_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("rejected"))

        result = await run(session, email("interview", interview_at=INTERVIEW_AT))

        assert (result.change, result.reason) == ("waiting", "closed_job")
        assert result.candidates == ((job_id, "Backend Engineer"),)
        assert (await job(session, job_id)).outcome == "rejected"
        assert await rounds(session, job_id) == []


async def test_SC004_the_same_outcome_again_is_recorded_and_a_different_one_waits(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("rejected"))

        same: UpdateOutcome = await run(session, email("rejected"))
        other: UpdateOutcome = await run(session, email("offer"))

        assert same.change == "recorded"
        assert (other.change, other.reason) == ("waiting", "closed_job")
        assert (await job(session, job_id)).outcome == "rejected"


async def test_FR012_an_interview_after_an_assessment_is_a_step_forward(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)

        result = await apply_update(
            _Known(session, 2), email("interview", interview_at=INTERVIEW_AT), NOW
        )

        assert result.change == "round_added"
        assert len(await rounds(session, job_id)) == 1
