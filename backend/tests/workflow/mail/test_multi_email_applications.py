"""007 T027 (SC-002, SC-003, SC-004, FR-017): several emails about one application, read in any
order over two checks, make one job with no duplicate round and no wrong outcome; and the
automatic updates over the whole corpus land on the right job with the right event.

The corpus is synthetic. A check lists mail newest first, so an order is made by dating the emails:
the email read first gets the newest date. Both Gmail accounts share the one fake mailbox here;
the second account's copy of an email is its own file with the same Message-ID."""

from __future__ import annotations

import dataclasses
import random
from datetime import timedelta
from email.utils import format_datetime, parsedate_to_datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.fixtures.application_emails import Application, Case, load_applications, load_multi
from tests.workflow.mail.test_check import Env, env  # noqa: F401 (the mail check fixture)
from tests.workflow.mail.test_check_updates import IN_WINDOW, no_http  # noqa: F401

from climb.mail.domain.mime import flatten_message
from climb.mail.domain.updates.query import PHRASES
from climb.mail.domain.updates.read import read_update
from climb.search.application.updates import JobUpdate, apply_update
from climb.search.infra.models import InterviewRoundRow, JobRow
from climb.search.infra.repos import JobsRepo
from climb.search.infra.updates_store import SqlUpdatesStore

APPLICATIONS = {a.id: a for a in load_multi()}
ORDERS = ["chronological", "reverse", "shuffle-1", "shuffle-2", "shuffle-3"]
AUTOMATIC = {"created", "moved", "round_added", "round_updated", "outcome_set"}


def all_findable(app: Application) -> bool:
    """Gmail finds an email by the search's phrases; an application with an email none of them
    matches cannot be read whole by a check (a known limit of the phrase list)."""
    return all(any(p in f"{e.subject} {e.body}".lower() for p in PHRASES) for e in app.emails)


def order_of(count: int, name: str) -> list[int]:
    """Which email (by step) is read in each position."""
    positions = list(range(count))
    if name == "reverse":
        positions.reverse()
    elif name.startswith("shuffle"):
        random.Random(int(name.rsplit("-", 1)[1])).shuffle(positions)
    return positions


def put(env: Env, case: Case, position: int) -> None:  # noqa: F811
    """The email in the mailbox, dated so that position 0 is the newest (read first)."""
    base = parsedate_to_datetime(IN_WINDOW)
    dated = dataclasses.replace(case, date=format_datetime(base - timedelta(minutes=position)))
    (env.mailbox / "messages" / f"{case.id}.eml").write_bytes(dated.raw())


async def jobs_and_rounds(
    env: Env,  # noqa: F811
) -> tuple[list[JobRow], dict[object, list[InterviewRoundRow]]]:
    async with env.sessions() as session:
        jobs = list(await session.scalars(select(JobRow)))
        rounds = list(await session.scalars(select(InterviewRoundRow)))
    by_job: dict[object, list[InterviewRoundRow]] = {}
    for r in sorted(rounds, key=lambda r: r.number):
        by_job.setdefault(r.job_id, []).append(r)
    return jobs, by_job


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("app_id", sorted(APPLICATIONS))
async def test_SC003_SC004_one_application_read_in_any_order_makes_one_job(
    env: Env,  # noqa: F811
    app_id: str,
    order: str,
) -> None:
    app: Application = APPLICATIONS[app_id]
    positions = order_of(len(app.emails), order)
    first_check = len(positions) // 2
    for place, step in enumerate(positions[:first_check]):
        put(env, app.emails[step], place)
    await env.check()
    for place, step in enumerate(positions):
        put(env, app.emails[step], place + 100 if place >= first_check else place)
    await env.check()

    jobs, rounds = await jobs_and_rounds(env)

    final = app.final
    assert len(jobs) == final["jobs"], "one application is one job (SC-003, FR-017)"
    (job,) = jobs
    mine = rounds.get(job.id, [])
    numbers = [r.number for r in mine]
    assert len(numbers) == len(set(numbers)), "no duplicate round (SC-003)"
    assert len(mine) <= len(final["rounds"]), "no round more than the application had (SC-003)"
    assert job.outcome in (final["outcome"], None), "never a different outcome (SC-004)"
    if order == "chronological" and all_findable(app):  # the whole story, in the order it happened
        assert job.outcome == final["outcome"]
        if not final.get("rounds_optional"):
            assert [(r.number, r.state) for r in mine] == [
                (r["number"], r["state"]) for r in final["rounds"]
            ]


async def test_SC002_automatic_updates_change_the_right_job_with_the_right_event(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """Each email with its own job already in the pipeline (the job is made and unmade inside one
    savepoint): of the changes made automatically, at most 1% the wrong job or the wrong event."""
    cases = [c for c in load_applications() if not c.extras.get("needs_ai")]
    day = parsedate_to_datetime(IN_WINDOW)
    automatic = wrong = 0
    async with sessions() as session:
        for case in cases:
            wanted = case.expected.get("job")
            flat = flatten_message(case.raw())
            read = read_update(
                case.sender,
                case.subject,
                [line.text for line in flat.lines],
                parsedate_to_datetime(case.date),
            )
            if wanted is None or read.kind != "update" or read.event is None:
                continue
            savepoint = await session.begin_nested()
            job = await JobsRepo(session).add(
                company_name=wanted["company"],
                title=wanted["title"],
                first_seen_at=day,
                last_seen_at=day,
                description="d",
                state="applied",
                applied_on=day.date(),
            )
            outcome = await apply_update(
                SqlUpdatesStore(session),
                JobUpdate(
                    event=read.event,
                    company=read.company,
                    role=read.role,
                    sent_on=parsedate_to_datetime(case.date).date(),
                    round_number=read.round_number,
                    interview_at=read.interview_at,
                ),
                day,
            )
            await savepoint.rollback()
            if outcome.change not in AUTOMATIC:
                continue
            automatic += 1
            if outcome.job_id != job.id or read.event != case.expected["event"]:
                wrong += 1
                print("wrong:", case.id, read.event, outcome.change)

    assert automatic >= 80, automatic
    assert wrong / automatic <= 0.01, f"{wrong} of {automatic} automatic updates were wrong"
