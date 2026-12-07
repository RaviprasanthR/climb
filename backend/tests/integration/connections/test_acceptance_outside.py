"""008 T014/T016: an acceptance email matches a request without a job (US3 AS1-AS3, AS5-AS7;
FR-009, FR-010, SC-002, SC-003) and its status can be set by the person. Real PostgreSQL,
synthetic data. Nothing is sent; no AI reads the email."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.connections.test_acceptances import EMAIL_AT, reading, take
from tests.integration.connections.test_record_outside import (
    NOW,
    POST,
    POSTING,
    record_outside,
)
from tests.integration.connections.test_record_request import a_contact, a_job, record, requests

from climb.connections.application.requests import RequestError, set_status, undo
from climb.connections_wiring import SqlNoticeStore

PROFILE = "https://www.linkedin.com/in/priya-rao-7a6b5c"


async def test_US3_AS1_a_profile_link_matches_a_request_without_a_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session, recipient_profile_link=PROFILE)
        done = await take(session, reading())
        [row] = await requests(session)
        assert done.outcome == "matched"
        assert (row.status, row.accepted_on, row.acceptance_id) == (
            "accepted",
            EMAIL_AT.date(),
            done.acceptance_id,
        )
        assert row.previous["status"] == "pending"


async def test_US3_AS2_one_exact_name_match_accepts_and_saves_the_link_on_the_request(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session)
        done = await take(session, reading(name=" priya  RAO "))
        [row] = await requests(session)
        assert (done.outcome, row.status) == ("matched", "accepted")
        assert row.recipient_profile_link == "https://www.linkedin.com/in/priya-rao-7a6b5c"


async def test_US3_a_name_that_differs_is_not_matched_and_waits(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session)
        done = await take(session, reading(name="Priya R.", link=None))
        [row] = await requests(session)
        assert (done.outcome, row.status) == ("unmatched", "pending")


async def test_US3_AS3_SC003_two_matches_change_nothing_and_ask(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await a_job(session)
        priya = await a_contact(session, job_id)
        await record(session, job_id, contact_id=priya)  # for the listed job, no link yet
        await record_outside(session)  # the same person for a post
        done = await take(session, reading(name="Priya Rao", link=None))
        assert done.outcome == "ambiguous"
        assert len(done.candidate_ids) == 2
        assert {r.status for r in await requests(session)} == {"pending"}


async def test_US3_AS6_the_same_email_read_again_changes_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session, recipient_profile_link=PROFILE)
        await take(session, reading())
        again = await take(session, reading())
        assert again.outcome == "unchanged"


async def test_US3_AS7_undo_of_a_matched_acceptance_returns_it_to_pending(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session, recipient_profile_link=PROFILE)
        await take(session, reading())
        [row] = await requests(session)
        view = await undo(SqlNoticeStore(session), row.id, NOW)
        await session.commit()
        assert view is not None
        assert view.status == "pending"


async def test_US3_AS5_FR009_the_person_marks_the_message_sent(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session, recipient_profile_link=PROFILE)
        await take(session, reading())
        [row] = await requests(session)
        view = await set_status(SqlNoticeStore(session), row.id, "messaged", NOW)
        await session.commit()
        assert (view.status, view.messaged_on) == ("messaged", NOW.date())
        back = await undo(SqlNoticeStore(session), row.id, NOW)
        assert back is not None
        assert back.status == "accepted"


async def test_FR009_messaged_needs_accepted_first(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session)
        [row] = await requests(session)
        with pytest.raises(RequestError) as caught:
            await set_status(SqlNoticeStore(session), row.id, "messaged", NOW)
        assert caught.value.reason == "not_allowed"


async def test_FR009_a_listed_job_request_cannot_be_marked_messaged_by_hand(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await a_job(session)
        priya = await a_contact(session, job_id)
        await record(session, job_id, contact_id=priya)
        [row] = await requests(session)
        with pytest.raises(RequestError) as caught:
            await set_status(SqlNoticeStore(session), row.id, "messaged", NOW)
        assert caught.value.reason == "use_recorded_message"


async def test_EC_a_message_recorded_on_a_job_never_moves_a_request_without_a_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    from tests.integration.connections.test_messaged import message

    async with sessions() as session:
        job_id = await a_job(session)
        priya = await a_contact(session, job_id)
        await record_outside(session, recipient_profile_link=PROFILE)
        await take(session, reading())
        await message(session, job_id, priya)
        [row] = await requests(session)
        assert row.status == "accepted"


async def test_EC_recorded_after_its_acceptance_was_read_it_can_be_marked_accepted_by_hand(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await take(session, reading(link=POST, message_id="early"))  # nothing recorded yet
        await record_outside(session, source_link=POSTING + "-x", reason="post")
        [row] = await requests(session)
        view = await set_status(SqlNoticeStore(session), row.id, "accepted", NOW)
        assert view.status == "accepted"
