"""007 T025 (FR-016, US3-AS4): one round per interview. A reminder, a calendar confirmation or a
reschedule of the same interview updates the open round; only a new round adds one. Real
PostgreSQL, synthetic data only."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.search.test_updates import INTERVIEW_AT, add_job, email, rounds, run

from climb.search.application.updates import UpdateChangedSinceError, undo_update
from climb.search.infra.updates_store import SqlUpdatesStore


async def test_US3_AS4_a_reminder_with_the_same_time_adds_no_round(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))

        again = await run(session, email("interview", interview_at=INTERVIEW_AT))

        assert (again.change, again.job_id) == ("recorded", job_id)
        assert len(await rounds(session, job_id)) == 1


async def test_FR016_a_new_time_for_the_open_round_updates_it_in_place(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))
        later = INTERVIEW_AT + timedelta(days=2)

        result = await run(session, email("interview", interview_at=later))

        (only,) = await rounds(session, job_id)
        assert (result.change, only.scheduled_at) == ("round_updated", later)
        assert result.before["rounds"][0]["scheduled_at"] == INTERVIEW_AT.isoformat()
        assert result.after["rounds"][0]["scheduled_at"] == later.isoformat()
        assert result.after["added_rounds"] == []


async def test_EC_an_email_with_no_date_then_one_with_a_date_is_one_round(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview"))

        result = await run(session, email("interview", interview_at=INTERVIEW_AT))
        undated = await run(session, email("interview"))

        (only,) = await rounds(session, job_id)
        assert (result.change, only.scheduled_at) == ("round_updated", INTERVIEW_AT)
        assert undated.change == "recorded"


async def test_FR016_a_higher_round_number_adds_a_round(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT, round_number=1))

        result = await run(
            session,
            email("interview", interview_at=INTERVIEW_AT + timedelta(days=7), round_number=2),
        )

        assert result.change == "round_added"
        assert [r.number for r in await rounds(session, job_id)] == [1, 2]


async def test_FR016_an_interview_with_no_open_round_adds_one(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        first = await run(session, email("interview", interview_at=INTERVIEW_AT))
        await run(session, email("round_cleared"))
        assert first.change == "round_added"

        assert [r.state for r in await rounds(session, job_id)] == ["cleared", "scheduled"]


async def test_US2_AS5_undoing_a_rescheduled_round_puts_the_time_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))
        result = await run(
            session, email("interview", interview_at=INTERVIEW_AT + timedelta(days=2))
        )

        await undo_update(
            SqlUpdatesStore(session), result.change, job_id, result.before, result.after
        )

        (only,) = await rounds(session, job_id)
        assert only.scheduled_at == INTERVIEW_AT


async def test_US2_AS6_a_time_the_person_changed_since_is_not_overwritten(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("interview", interview_at=INTERVIEW_AT))
        result = await run(
            session, email("interview", interview_at=INTERVIEW_AT + timedelta(days=2))
        )
        store = SqlUpdatesStore(session)
        (only,) = await rounds(session, job_id)
        await store.set_round_time(only.id, INTERVIEW_AT + timedelta(days=5))

        with pytest.raises(UpdateChangedSinceError) as raised:
            await undo_update(store, result.change, job_id, result.before, result.after)

        assert raised.value.field == "round"
