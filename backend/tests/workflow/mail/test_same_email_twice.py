"""007 T023 (FR-014, SC-003): one email is applied once, however many times and from whichever
account it is read. The two copies have their own Gmail ids and share a Message-ID."""

from __future__ import annotations

import dataclasses

from sqlalchemy import select
from tests.fixtures.application_emails import load_applications
from tests.workflow.mail.test_check import Env, env  # noqa: F401 (the mail check fixture)
from tests.workflow.mail.test_check_applies_updates import applied_job, the_job
from tests.workflow.mail.test_check_updates import (  # noqa: F401
    IN_WINDOW,
    case_named,
    no_http,
    readings,
)

from climb.mail.infra.models import ApplicationReadingRow
from climb.search.infra.models import InterviewRoundRow


def copy_of(env: Env, name: str, as_id: str) -> None:  # noqa: F811
    case = dataclasses.replace(case_named(load_applications(), name), date=IN_WINDOW)
    (env.mailbox / "messages" / f"{as_id}.eml").write_bytes(case.raw())


async def rounds(env: Env) -> int:  # noqa: F811
    async with env.sessions() as session:
        return len(list(await session.scalars(select(InterviewRoundRow))))


async def test_FR014_the_same_email_from_both_accounts_adds_one_round(env: Env) -> None:  # noqa: F811
    await applied_job(env, "Tyrell Software", "Android Developer")
    copy_of(env, "app-interview-01", "account-a-1")
    copy_of(env, "app-interview-01", "account-b-1")

    await env.check()

    assert await rounds(env) == 1
    async with env.sessions() as session:
        rows = list(await session.scalars(select(ApplicationReadingRow)))
    assert len(rows) == 1
    assert rows[0].message_key is not None


async def test_FR014_a_copy_in_a_later_check_changes_nothing(env: Env) -> None:  # noqa: F811
    job_id = await applied_job(env, "Cyberdyne Analytics", "Engineering Manager")
    copy_of(env, "app-rejected-01", "first")
    await env.check()
    copy_of(env, "app-rejected-01", "second")

    await env.check()

    async with env.sessions() as session:
        assert len(list(await session.scalars(select(ApplicationReadingRow)))) == 1
    assert (await the_job(env, job_id)).outcome == "rejected"
    assert len(await readings(env)) == 1
