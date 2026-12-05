"""007 T026 (FR-010, FR-015, US3-AS8): the tracker's waiting answers and the person's choice.
Real PostgreSQL, synthetic data only."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.search.test_updates import NOW, add_job, email, job, run

from climb.search.application.updates import CannotCreateError, resolve_update
from climb.search.infra.updates_store import SqlUpdatesStore


async def test_FR010_two_matching_jobs_wait_and_list_both(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        one = await add_job(session, "Backend Engineer")
        two = await add_job(session, "Backend Engineer II")

        result = await run(session, email("interview"))

        assert (result.change, result.reason) == ("waiting", "two_jobs")
        assert {c[0] for c in result.candidates} == {one, two}


async def test_FR010_an_email_naming_no_company_waits(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await add_job(session)

        result = await run(session, email("offer", company=None))

        assert (result.change, result.reason) == ("waiting", "no_company")


async def test_EC_a_recruiter_cold_message_cannot_make_a_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        waiting = await run(session, email("interview"))
        assert waiting.reason == "no_job"

        with pytest.raises(CannotCreateError):
            await resolve_update(
                SqlUpdatesStore(session),
                email("interview"),
                None,
                NOW,
                reading_id=None,  # type: ignore[arg-type]
            )


async def test_FR015_the_chosen_job_takes_the_email_even_after_an_outcome(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await add_job(session)
        await run(session, email("rejected"))

        result = await resolve_update(
            SqlUpdatesStore(session),
            email("offer"),
            job_id,
            NOW,
            reading_id=None,  # type: ignore[arg-type]
        )

        assert result.change == "outcome_set"
        assert (await job(session, job_id)).outcome == "offer"
