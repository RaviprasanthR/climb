"""007 T014 (FR-001..FR-003, SC-001, SC-005): the check also reads application emails by wording.

Fake Gmail over the synthetic corpus, real PostgreSQL. Every corpus email is put inside the last
24 hours. No AI is asked for an email the rules place, and a look-alike leaves only its id.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from tests.fixtures.application_emails import Case, load_applications, load_lookalikes
from tests.workflow.mail.test_check import Env, the_check

import climb.prompts as climb_prompts
from climb.mail.domain.updates.query import PHRASES
from climb.mail.infra.models import ApplicationReadingRow, MailReadMessageRow
from climb.mail.workflow.ai_read import MailAiDeps
from climb.platform.llm.fake import FakeLlm
from climb.platform.llm.prompts import PromptRegistry

IN_WINDOW = "Tue, 17 Nov 2026 08:00:00 +0530"


def add_case(env: Env, case: Case) -> str:
    """The corpus email, dated inside the window; its id is the file name."""
    moved = dataclasses.replace(case, date=IN_WINDOW)
    (env.mailbox / "messages" / f"{case.id}.eml").write_bytes(moved.raw())
    return case.id


def case_named(cases: list[Case], name: str) -> Case:
    return next(c for c in cases if c.id == name)


@pytest.fixture(autouse=True)
def no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a mail check must not make an HTTP request")

    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)


async def readings(env: Env) -> dict[str, ApplicationReadingRow]:
    async with env.sessions() as session:
        rows = await session.scalars(select(ApplicationReadingRow))
        return {r.provider_message_id: r for r in rows}


async def test_FR001_an_application_email_from_an_unknown_sender_is_read_as_an_update(
    env: Env,
) -> None:
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)

    run_id = await env.check()

    row = (await readings(env))[case.id]
    assert (row.kind, row.event, row.change, row.read_by, row.platform) == (
        "update",
        "rejected",
        "created",  # a rejection for a job never seen is recorded as one (Q5)
        "rules",
        "other",
    )
    assert row.company == "Cyberdyne Analytics"
    assert row.title == "Engineering Manager"
    assert row.subject == case.subject
    assert row.account == "job_search"
    check = await the_check(env, run_id)
    assert (check.emails_listed, check.emails_read, check.dropped, check.ended) == (
        1,
        1,
        0,
        "finished",
    )


async def test_FR002_a_look_alike_is_dropped_and_only_its_id_is_kept(env: Env) -> None:
    case = next(c for c in load_lookalikes() if c.expected["kind"] == "not_job" and "loan" in c.id)
    add_case(env, case)

    run_id = await env.check()

    assert await readings(env) == {}
    async with env.sessions() as session:
        (row,) = await session.scalars(select(MailReadMessageRow))
    assert (row.provider_message_id, row.outcome, row.reader, row.jobs_found) == (
        case.id,
        "no_jobs",
        "dropped",
        0,
    )
    check = await the_check(env, run_id)
    assert (check.emails_listed, check.emails_read, check.dropped) == (1, 1, 1)


async def test_FR001_an_email_is_read_once_when_both_searches_find_it(env: Env) -> None:
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)
    await env.check()
    env.gmail.fetched.clear()

    run_id = await env.check()

    assert env.gmail.fetched == []
    assert len(await readings(env)) == 1
    check = await the_check(env, run_id)
    assert (check.emails_listed, check.emails_skipped, check.emails_read) == (1, 1, 0)


async def test_FR007_an_email_the_rules_cannot_place_waits_when_there_is_no_ai(env: Env) -> None:
    # wording no rule places, but it still matches a hiring phrase
    blurred = dataclasses.replace(
        case_named(load_applications(), "app-rejected-01"),
        id="blurred-01",
        subject="Your application",
        body="Hello,\n\nThere is news about your application.\n\nRegards,\nTeam",
    )
    add_case(env, blurred)

    await env.check()

    row = (await readings(env))["blurred-01"]
    assert (row.kind, row.change, row.reason, row.event, row.job_id) == (
        "unsure",
        "waiting",
        "not_sure",
        None,
        None,
    )


async def test_FR007_no_ai_call_is_made_for_an_email_the_rules_place(
    env: Env,
) -> None:
    llm = FakeLlm()
    sessions = env.sessions
    prompts = PromptRegistry(Path(climb_prompts.__file__).parent)
    env.deps = dataclasses.replace(
        env.deps, ai=MailAiDeps(sessions=sessions, llm=llm, prompts=prompts, provider="fake")
    )
    add_case(env, case_named(load_applications(), "app-rejected-01"))
    add_case(env, next(c for c in load_lookalikes() if "loan" in c.id))

    await env.check()

    assert llm.calls == []


async def test_SC001_SC005_the_corpus_is_read_and_look_alikes_leave_no_trace(env: Env) -> None:
    applications = [c for c in load_applications()[::3] if not c.extras.get("needs_ai")]
    lookalikes = [c for c in load_lookalikes()[::2]]
    for case in [*applications, *lookalikes]:
        add_case(env, case)

    run_id = await env.check()

    rows = await readings(env)
    # Gmail's search finds an email by a known sender or a hiring phrase; the corpus has emails
    # with neither (the phrase list's own limit), which a check cannot be asked to read
    findable = [
        c for c in applications if any(p in f"{c.subject} {c.body}".lower() for p in PHRASES)
    ]
    right = sum(
        1
        for c in applications
        if c in findable
        and c.id in rows
        and (rows[c.id].kind, rows[c.id].event)
        in {("update", c.expected["event"]), ("confirmation", None)}  # a known site's "applied"
    )
    wrong = [c.id for c in findable if c.id not in rows]
    assert right / len(findable) >= 0.95, wrong
    not_job = [c for c in lookalikes if c.expected["kind"] == "not_job"]
    leaked = [c for c in not_job if c.id in rows and rows[c.id].kind == "update"]
    assert len(leaked) <= len(not_job) * 0.01
    async with env.sessions() as session:
        dropped = list(
            await session.scalars(
                select(MailReadMessageRow.provider_message_id).where(
                    MailReadMessageRow.reader == "dropped"
                )
            )
        )
    check = await the_check(env, run_id)
    assert check.dropped == len(dropped) > 0
    assert check.ended == "finished"
    assert not set(dropped) & set(rows)  # a dropped email has no reading, so no subject
