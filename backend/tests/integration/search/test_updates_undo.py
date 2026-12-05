"""007 T020 (FR-013, SC-007, US2-AS5/6): Undo puts back what an email changed, while the job is as
the email left it. Every event. Real PostgreSQL, synthetic data only."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.search.test_updates import NOW, add_job, email, rounds

from climb.search.application.updates import (
    JobUpdate,
    UpdateChangedSinceError,
    UpdateOutcome,
    apply_update,
    undo_update,
)
from climb.search.infra.interviews_repo import InterviewsRepo
from climb.search.infra.models import InterviewRoundRow, JobRow
from climb.search.infra.updates_store import SqlUpdatesStore

DAY = date(2026, 11, 27)


async def apply(session: AsyncSession, update: JobUpdate) -> UpdateOutcome:
    return await apply_update(SqlUpdatesStore(session), update, NOW)


async def undo(session: AsyncSession, result: UpdateOutcome) -> None:
    assert result.job_id is not None
    await undo_update(
        SqlUpdatesStore(session), result.change, result.job_id, result.before, result.after
    )


async def job(session: AsyncSession, job_id: UUID) -> JobRow:
    return await session.get_one(JobRow, job_id, populate_existing=True)


@pytest.mark.parametrize("event", ["rejected", "offer", "closed"])
async def test_US2_AS5_undoing_an_outcome_restores_the_outcome_and_the_open_round(
    sessions: async_sessionmaker[AsyncSession], event: str
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await apply(session, email("interview"))
        result = await apply(session, email(event))

        await undo(session, result)

        row = await job(session, job_id)
        assert (row.outcome, row.outcome_on) == (None, None)
        assert [r.state for r in await rounds(session, job_id)] == ["scheduled"]


async def test_US2_AS5_undoing_an_interview_removes_the_round_it_added(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        result = await apply(session, email("interview"))

        await undo(session, result)

        assert await rounds(session, job_id) == []


async def test_US2_AS5_undoing_round_cleared_reopens_the_round_and_removes_the_next(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await apply(session, email("interview"))
        result = await apply(session, email("round_cleared"))

        await undo(session, result)

        assert [(r.number, r.state) for r in await rounds(session, job_id)] == [(1, "scheduled")]


@pytest.mark.parametrize("event", ["under_review", "assessment"])
async def test_US2_AS5_undoing_a_recorded_step_changes_nothing(
    sessions: async_sessionmaker[AsyncSession], event: str
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        result = await apply(session, email(event))

        await undo(session, result)

        assert (await job(session, job_id)).outcome is None
        assert await rounds(session, job_id) == []


async def test_US2_AS5_undoing_a_rejection_for_a_job_never_seen_removes_that_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        result = await apply(session, email("rejected"))
        assert result.change == "created"

        await undo(session, result)

        assert list(await session.scalars(select(JobRow))) == []


async def test_US2_AS6_a_changed_outcome_is_refused_naming_the_field(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        result = await apply(session, email("rejected"))
        await SqlUpdatesStore(session).set_outcome(job_id, "closed", DAY)

        with pytest.raises(UpdateChangedSinceError) as refused:
            await undo(session, result)

        assert refused.value.field == "outcome"
        assert (await job(session, job_id)).outcome == "closed"  # nothing was put back


async def test_US2_AS6_a_round_with_questions_is_not_removed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        result = await apply(session, email("interview"))
        (added,) = await rounds(session, job_id)
        await InterviewsRepo(session).add_question(added.id, "What is a mutex?", None)

        with pytest.raises(UpdateChangedSinceError) as refused:
            await undo(session, result)

        assert refused.value.field == "round"
        assert len(await rounds(session, job_id)) == 1


async def test_US2_AS6_a_round_whose_state_the_person_changed_is_refused(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await apply(session, email("interview"))
        result = await apply(session, email("rejected"))  # the open round is marked failed
        (failed,) = await rounds(session, job_id)
        await InterviewsRepo(session).update_round(failed.id, {"state": "cleared"})

        with pytest.raises(UpdateChangedSinceError) as refused:
            await undo(session, result)

        assert refused.value.field == "round"


async def test_US2_AS5_an_interview_round_row_count_stays_with_the_person_after_undo(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """A round the person added by hand is never touched by an Undo of an email's round."""
    async with sessions() as session:
        job_id = await add_job(session)
        await InterviewsRepo(session).add_round(job_id, kind="technical")
        result = await apply(session, email("interview"))

        await undo(session, result)

        assert [r.kind for r in await rounds(session, job_id)] == ["technical"]
        assert len(list(await session.scalars(select(InterviewRoundRow)))) == 1
