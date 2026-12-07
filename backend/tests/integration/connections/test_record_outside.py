"""008 T005/T011: recording a request without a listed job (US1 AS1-AS4, AS6; US2 AS1-AS3;
FR-003, FR-005, FR-006, SC-006). Real PostgreSQL, synthetic data. Nothing is sent."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.connections.test_record_request import a_job, requests

from climb.connections.application.requests import (
    RecordedOutside,
    RequestError,
    RequestStore,
    record_outside_request,
    undo,
)
from climb.connections.infra.models import ConnectionRequestRow
from climb.connections_wiring import SqlNoticeStore, SqlRequestStore
from climb.search.infra.models import CompanyRow, ContactRow, JobRow

NOW = datetime(2026, 12, 7, 9, tzinfo=UTC)
TODAY = NOW.date()
POST = "https://www.linkedin.com/posts/priya-rao_hiring-123"
POSTING = "https://careers.globex.example/jobs/42"


async def record_outside(
    session: AsyncSession, store: RequestStore | None = None, **over: object
) -> RecordedOutside:
    fields: dict[str, object] = {
        "reason": "post",
        "recipient_name": "Priya Rao",
        "source_link": POST,
        "today": TODAY,
        "now": NOW,
    }
    result = await record_outside_request(
        store or SqlRequestStore(session),
        **(fields | over),  # type: ignore[arg-type]
    )
    await session.commit()
    return result


async def count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_US1_AS1_a_post_request_is_saved_pending_with_no_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        done = await record_outside(session, note="backend team, mentioned Go")
        [row] = await requests(session)
        assert row.id == done.id
        assert (row.reason, row.status, row.sent_on) == ("post", "pending", TODAY)
        assert (row.job_id, row.outreach_record_id, row.contact_id) == (None, None, None)
        assert (row.contact_name, row.source_link, row.note) == (
            "Priya Rao",
            POST,
            "backend team, mentioned Go",
        )
        assert row.remind_on == TODAY + timedelta(days=7)
        assert done.undo_until == NOW + timedelta(days=7)
        assert row.recording_undo_until == done.undo_until


async def test_US1_AS2_optional_details_are_kept_and_nothing_else_is_created(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await a_job(session)
        await record_outside(
            session,
            recipient_role="Engineering Manager",
            source_company="Acme",
            recipient_profile_link="https://www.linkedin.com/in/priya-rao",
        )
        [row] = await requests(session)
        assert (row.recipient_role, row.source_company) == ("Engineering Manager", "Acme")
        assert row.recipient_profile_link == "https://www.linkedin.com/in/priya-rao"
        # FR-003, SC-006: no job, company or contact was created or changed
        assert await count(session, JobRow) == 1
        assert await count(session, CompanyRow) == 1
        assert await count(session, ContactRow) == 0
        job = await session.get_one(JobRow, job_id, populate_existing=True)
        assert job.state == "explore"


async def test_US1_AS3_an_earlier_date_is_kept(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        await record_outside(session, sent_on=TODAY - timedelta(days=3))
        [row] = await requests(session)
        assert row.sent_on == TODAY - timedelta(days=3)
        assert row.remind_on == TODAY + timedelta(days=4)  # the 7 days count from the sent date


async def test_FR006_a_future_date_is_refused(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        with pytest.raises(RequestError) as caught:
            await record_outside(session, sent_on=TODAY + timedelta(days=1))
        assert caught.value.reason == "date_in_future"
        assert await requests(session) == []


async def test_FR005_the_same_person_and_post_twice_is_already_recorded(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        first = await record_outside(session)
        with pytest.raises(RequestError) as caught:
            await record_outside(session, recipient_name="priya  RAO", source_link=POST + "/?x=1")
        assert caught.value.reason == "already_recorded"
        assert caught.value.ref == first.id
        # a different post by the same person is a different request
        await record_outside(session, source_link=POST + "-2")
        assert len(await requests(session)) == 2


async def test_FR005_after_gave_up_a_new_one_may_be_recorded(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session)
        [row] = await requests(session)
        row.status, row.closed_on = "gave_up", TODAY
        await session.commit()
        await record_outside(session)
        assert len(await requests(session)) == 2


async def test_US2_AS1_a_posting_request_keeps_title_and_company(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(
            session,
            reason="posting",
            source_link=POSTING,
            recipient_name="Sam Lee",
            source_title="Backend Engineer",
            source_company="Globex",
        )
        [row] = await requests(session)
        assert (row.reason, row.source_title, row.source_company) == (
            "posting",
            "Backend Engineer",
            "Globex",
        )
        assert await count(session, JobRow) == 0  # AS3: no job is added; nothing is linked


async def test_US2_AS2_a_posting_without_title_or_company_is_refused(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        for missing in ("source_title", "source_company"):
            args = {"source_title": "Backend Engineer", "source_company": "Globex"}
            with pytest.raises(RequestError) as caught:
                await record_outside(
                    session, reason="posting", source_link=POSTING, **(args | {missing: None})
                )
            assert (caught.value.reason, caught.value.field) == ("missing_field", missing)
        assert await requests(session) == []


async def test_US2_AS3_the_same_person_and_posting_twice_is_already_recorded(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        args = {
            "reason": "posting",
            "source_link": POSTING,
            "source_title": "Backend Engineer",
            "source_company": "Globex",
        }
        await record_outside(session, **args)
        with pytest.raises(RequestError) as caught:
            await record_outside(session, **args)
        assert caught.value.reason == "already_recorded"


async def test_US1_AS4_undo_within_seven_days_removes_the_request(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        done = await record_outside(session)
        store = SqlNoticeStore(session)
        assert await undo(store, done.id, NOW + timedelta(days=6)) is None
        await session.commit()
        assert await requests(session) == []


async def test_FR008_undo_after_the_window_is_expired(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        done = await record_outside(session)
        with pytest.raises(RequestError) as caught:
            await undo(SqlNoticeStore(session), done.id, NOW + timedelta(days=8))
        assert caught.value.reason == "undo_expired"
        assert len(await requests(session)) == 1


async def test_FR008_a_status_change_is_undone_first_then_the_recording(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    from climb.connections.application.requests import set_status

    async with sessions() as session:
        done = await record_outside(session)
        store = SqlNoticeStore(session)
        await set_status(store, done.id, "accepted", NOW)
        await session.commit()
        view = await undo(store, done.id, NOW)
        await session.commit()
        assert view is not None
        assert view.status == "pending"
        assert await undo(store, done.id, NOW) is None
        await session.commit()
        assert await requests(session) == []


async def test_FR015_FR016_views_list_it_with_no_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await a_job(session)
        await record_outside(session, note="n")
        views = await SqlRequestStore(session).views(None)
        [view] = views
        assert (view.reason, view.job_id, view.job_title, view.company) == (
            "post",
            None,
            None,
            None,
        )
        assert (view.source_link, view.note, view.contact_name) == (POST, "n", "Priya Rao")
        assert view.outreach_record_id is None
        assert view.undo_until == NOW + timedelta(days=7)
        # FR-016: never on a job page
        assert await SqlRequestStore(session).views_for_job(job_id) == []
        assert await count(session, ConnectionRequestRow) == 1
