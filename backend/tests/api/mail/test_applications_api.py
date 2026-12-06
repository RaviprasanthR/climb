"""004 T012 and T018: applications recorded from confirmations over the API (FR-013, FR-016,
FR-016a, SC-007, US1 AS6). Synthetic data only."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.api_main import create_app
from climb.mail.api.applications import (
    ApplicationsApiDeps,
    create_applications_router,
    create_job_updates_router,
)
from climb.mail.api.corrections import CorrectionsApiDeps, create_corrections_router
from climb.mail.application.ports import ReadEmail
from climb.mail.domain.confirmations.readers import ConfirmationJob
from climb.mail.domain.updates.read import ReadUpdate
from climb.mail.infra.models import ApplicationReadingRow
from climb.mail_wiring import SqlApplications, record_confirmation, record_update
from climb.platform.clock import FakeClock
from climb.platform.config.settings import Settings
from climb.search.infra.models import JobRow
from climb.search.infra.repos import JobsRepo

NOW = datetime(2026, 11, 28, 9, tzinfo=UTC)
URL = "/api/v1/mail/applications"


@dataclass
class Env:
    client: httpx.AsyncClient
    sessions: async_sessionmaker[AsyncSession]
    clock: FakeClock


@pytest.fixture
async def env(sessions: async_sessionmaker[AsyncSession], tmp_path: Path) -> AsyncIterator[Env]:
    clock = FakeClock(NOW)
    app = create_app(
        Settings(),
        frontend_dist=tmp_path / "none",
        routers=[
            create_applications_router(
                ApplicationsApiDeps(sessions, SqlApplications(sessions), clock)
            ),
            create_job_updates_router(
                ApplicationsApiDeps(sessions, SqlApplications(sessions), clock)
            ),
            create_corrections_router(CorrectionsApiDeps(sessions)),
        ],
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield Env(client, sessions, clock)


async def read(env: Env, message_id: str, company: str = "Acme", title: str = "Engineer") -> None:
    job = ConfirmationJob(company, title, None, date(2026, 11, 27), "linkedin", "linkedin")
    email = ReadEmail(message_id, "jobs-noreply@linkedin.com", NOW, "read", "x", [], [], job)
    async with env.sessions() as session:
        await record_confirmation(session, email, None, NOW)  # type: ignore[arg-type]
        await session.commit()


async def items(env: Env, **params: object) -> list[dict[str, object]]:
    return (await env.client.get(URL, params=params)).json()["items"]  # type: ignore[no-any-return]


async def test_FR016a_the_notice_counts_until_the_summary_is_opened(env: Env) -> None:
    await read(env, "m1")
    await read(env, "m2", company="Initech")

    assert (await env.client.get(f"{URL}/notice")).json() == {"changed": 2, "waiting": 0}
    assert len(await items(env, unseen=True)) == 2
    assert (await env.client.post(f"{URL}/seen")).status_code == 204
    assert (await env.client.get(f"{URL}/notice")).json() == {"changed": 0, "waiting": 0}
    assert len(await items(env)) == 2


async def test_US1_AS6_undo_removes_a_created_job(env: Env) -> None:
    await read(env, "m1")
    [reading] = await items(env)

    response = await env.client.post(f"{URL}/{reading['id']}/undo")

    assert response.status_code == 200
    async with env.sessions() as session:
        assert await session.get(JobRow, reading["job_id"]) is None
    assert (await items(env))[0]["undone"] is True


async def test_FR016_undo_after_7_days_and_after_a_change_is_refused(env: Env) -> None:
    await read(env, "m1")
    await read(env, "m2", company="Initech")
    first, second = sorted(await items(env), key=lambda i: str(i["company"]))
    async with env.sessions() as session:
        row = await session.get(JobRow, second["job_id"])
        assert row is not None
        row.applied_on = date(2026, 11, 20)
        await session.commit()

    changed = await env.client.post(f"{URL}/{second['id']}/undo")
    env.clock.advance(timedelta(days=8))
    expired = await env.client.post(f"{URL}/{first['id']}/undo")
    missing = await env.client.post(f"{URL}/00000000-0000-7000-8000-000000000000/undo")

    assert (changed.status_code, changed.json()["reason"]) == (409, "changed_since")
    assert (expired.status_code, expired.json()["reason"]) == (409, "undo_expired")
    assert missing.status_code == 404


async def test_FR013_a_left_for_person_reading_is_resolved_once(env: Env) -> None:
    async with env.sessions() as session:
        for title in ("Engineer", "Engineer."):
            await JobsRepo(session).add(
                company_name="Acme",
                title=title,
                first_seen_at=NOW,
                last_seen_at=NOW,
                description="d",
                state="explore",
            )
        await session.commit()
    await read(env, "m1")
    [reading] = await items(env)
    assert reading["change"] == "left_for_person"
    assert len(reading["candidates"]) == 2  # type: ignore[arg-type]

    bad = await env.client.post(f"{URL}/{reading['id']}/resolve", json={})
    stranger = await env.client.post(
        f"{URL}/{reading['id']}/resolve", json={"job_id": "01900000-0000-7000-8000-000000000000"}
    )
    chosen = await env.client.post(
        f"{URL}/{reading['id']}/resolve",
        json={"job_id": reading["candidates"][1]["id"]},  # type: ignore[index]
    )
    again = await env.client.post(f"{URL}/{reading['id']}/resolve", json={"add_as_new": True})

    assert bad.status_code == 422
    assert (stranger.status_code, stranger.json()["reason"]) == (422, "not_a_candidate")
    assert chosen.status_code == 200
    assert (again.status_code, again.json()["reason"]) == (409, "already_resolved")
    async with env.sessions() as session:
        row = await session.get(JobRow, chosen.json()["job_id"])
        assert row is not None
        assert row.state == "applied"


async def test_EC_an_email_the_tables_refuse_skips_only_itself(env: Env) -> None:
    from climb.mail_wiring import _record_application_email
    from climb.search.domain.normalize import canonical_url

    link = "https://boards.example.com/acme/jobs/1"
    async with env.sessions() as session:  # a staged job already holds the link
        await JobsRepo(session).add(
            company_name="Acme",
            title="Engineer",
            first_seen_at=NOW,
            last_seen_at=NOW,
            description="d",
            state="staged",
            canonical_url=canonical_url(link),
        )
        await session.commit()
    clash = ConfirmationJob(
        "Acme", "Engineer", None, date(2026, 11, 27), "other", "other_site", link=link
    )
    good = ConfirmationJob("Initech", "Engineer", None, date(2026, 11, 27), "linkedin", "linkedin")
    emails = [
        ReadEmail(mid, "jobs-noreply@linkedin.com", NOW, "read", "x", [], [], job)
        for mid, job in (("m1", clash), ("m2", good))
    ]
    async with env.sessions() as session:
        changed = [
            await _record_application_email(session, e, None, NOW)  # type: ignore[arg-type]
            for e in emails
        ]
        await session.commit()

    assert changed == [0, 1]
    assert [i["company"] for i in await items(env)] == ["Initech"]


async def read_update(env: Env, message_id: str, event: str, job_id: object = None) -> None:
    update = ReadUpdate("update", event, "Initech", "Backend Engineer")  # type: ignore[arg-type]
    email = ReadEmail(
        message_id,
        "no-reply@icims.com",
        NOW,
        "read",
        "update:rules",
        [],
        [],
        update=update,
        subject="Update on your application",
        site="icims",
    )
    async with env.sessions() as session:
        await record_update(session, email, None, NOW)  # type: ignore[arg-type]
        await session.commit()


async def applied_job(env: Env) -> object:
    async with env.sessions() as session:
        job = await JobsRepo(session).add(
            company_name="Initech",
            title="Backend Engineer",
            first_seen_at=NOW,
            last_seen_at=NOW,
            description="d",
            state="applied",
            applied_on=date(2026, 11, 10),
        )
        await session.commit()
        return job.id


async def test_US2_AS5_undo_puts_a_rejection_back_and_a_later_read_does_not_apply_it_again(
    env: Env,
) -> None:
    job_id = await applied_job(env)
    await read_update(env, "m1", "rejected")
    [reading] = await items(env)
    assert (reading["change"], reading["job_id"]) == ("outcome_set", str(job_id))

    response = await env.client.post(f"{URL}/{reading['id']}/undo")

    assert response.status_code == 200
    async with env.sessions() as session:
        row = await session.get_one(JobRow, job_id, populate_existing=True)
        assert row.outcome is None
    await read_update(env, "m1", "rejected")  # the same email, read again
    async with env.sessions() as session:
        row = await session.get_one(JobRow, job_id, populate_existing=True)
        assert row.outcome is None


async def test_US2_AS6_undo_is_refused_when_the_outcome_changed_and_names_the_field(
    env: Env,
) -> None:
    job_id = await applied_job(env)
    await read_update(env, "m1", "rejected")
    [reading] = await items(env)
    async with env.sessions() as session:
        row = await session.get_one(JobRow, job_id)
        row.outcome = "closed"
        await session.commit()

    response = await env.client.post(f"{URL}/{reading['id']}/undo")

    assert response.status_code == 409
    assert (response.json()["reason"], response.json()["field"]) == ("changed_since", "outcome")


async def test_FR013_the_list_says_what_the_email_said_and_what_it_changed(env: Env) -> None:
    await applied_job(env)
    await read_update(env, "m1", "rejected")

    [reading] = await items(env)

    assert (reading["event"], reading["change"], reading["outcome"]) == (
        "rejected",
        "outcome_set",
        "rejected",
    )
    assert (reading["sender"], reading["subject"], reading["read_by"]) == (
        "no-reply@icims.com",
        "Update on your application",
        "rules",
    )
    assert (reading["company"], reading["title"], reading["reason"]) == (
        "Initech",
        "Backend Engineer",
        None,
    )


async def test_FR013_the_notice_counts_changes_and_waiting_emails_apart(env: Env) -> None:
    await applied_job(env)
    await read_update(env, "m1", "under_review")  # a step recorded on the job: a change
    await read_update(env, "m2", "interview")  # a round added: a change
    async with env.sessions() as session:  # nothing at Hooli: this one waits (no_job)
        email = ReadEmail(
            "m3",
            "no-reply@icims.com",
            NOW,
            "read",
            "update:rules",
            [],
            [],
            update=ReadUpdate("update", "interview", "Hooli", "QA Engineer"),
            subject="Interview",
            site="icims",
        )
        await record_update(session, email, None, NOW)  # type: ignore[arg-type]
        await session.commit()

    assert (await env.client.get(f"{URL}/notice")).json() == {"changed": 2, "waiting": 1}
    waiting = [i for i in await items(env) if i["change"] == "waiting"]
    assert [(w["reason"], w["job_id"]) for w in waiting] == [("no_job", None)]


async def test_review_two_checks_reading_one_email_at_once_keep_the_first_and_skip_the_second(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    import climb.mail_wiring as wiring

    await read_update(env, "m-race", "rejected")
    real = wiring._already_applied
    calls = 0

    async def blind_once(session: AsyncSession, email: ReadEmail) -> bool:
        nonlocal calls
        calls += 1
        return False if calls == 1 else await real(session, email)  # the loser's first look

    monkeypatch.setattr(wiring, "_already_applied", blind_once)

    await read_update(env, "m-race", "rejected")  # must not raise or lose the batch

    async with env.sessions() as session:
        rows = (await session.scalars(select(ApplicationReadingRow))).all()
    assert [r.provider_message_id for r in rows] == ["m-race"]
