"""007 T033 (FR-022, FR-023, US6-AS1..4): a check has a scope. ``updates`` reads application
emails only and runs beside a search or an alerts check; ``alerts`` reads job alerts only; the
schedule reads both. An email of the other kind gets no already-read record."""

from __future__ import annotations

import dataclasses

import pytest
from sqlalchemy import select, text
from tests.fixtures.application_emails import load_applications
from tests.workflow.mail.test_check import Env, env, the_check, the_run  # noqa: F401
from tests.workflow.mail.test_check_updates import (  # noqa: F401
    IN_WINDOW,
    add_case,
    case_named,
    no_http,
    readings,
)

from climb.mail.application.ports import CheckNotReadyError, CheckRunningError
from climb.mail.infra.fake_gmail import MessagePage
from climb.mail.infra.models import ApplicationReadingRow, MailReadMessageRow
from climb.mail.infra.repos import ConnectionRepo
from climb.platform.runtime.infra.models import WorkflowRunRow


async def read_ids(env: Env) -> set[str]:  # noqa: F811
    async with env.sessions() as session:
        return set(await session.scalars(select(MailReadMessageRow.provider_message_id)))


async def test_US6_AS1_an_updates_check_runs_beside_a_search(env: Env) -> None:  # noqa: F811
    first = await env.runs.start(trigger="button", now=env.clock.now(), scope="alerts")

    second = await env.runs.start(trigger="home", now=env.clock.now(), scope="updates")

    assert second.scope == "updates"
    run = await the_run(env, second.search_run_id)
    assert (run.mode, run.rule_set_id) == ("mail_updates", None)
    async with env.sessions() as session:
        workflow = await session.get_one(WorkflowRunRow, run.workflow_run_id)
    assert workflow.workflow == "mail_updates"
    assert first.search_run_id != second.search_run_id


async def test_US6_AS1_an_updates_check_needs_no_approved_rules(env: Env) -> None:  # noqa: F811
    async with env.sessions() as session:
        await session.execute(text("DELETE FROM app.search_rule_sets"))
        await session.commit()

    started = await env.runs.start(trigger="home", now=env.clock.now(), scope="updates")

    assert started.scope == "updates"
    with pytest.raises(CheckNotReadyError):  # an alerts check still does
        await env.runs.start(trigger="button", now=env.clock.now(), scope="alerts")


async def test_US6_AS2_a_second_press_answers_the_check_that_is_running(env: Env) -> None:  # noqa: F811
    first = await env.runs.start(trigger="home", now=env.clock.now(), scope="updates")

    with pytest.raises(CheckRunningError) as error:
        await env.runs.start(trigger="home", now=env.clock.now(), scope="updates")

    assert error.value.search_run_id == first.search_run_id


async def test_US6_AS2_a_second_alerts_press_answers_the_alerts_check(env: Env) -> None:  # noqa: F811
    first = await env.runs.start(trigger="button", now=env.clock.now(), scope="alerts")

    with pytest.raises(CheckRunningError) as error:
        await env.runs.start(trigger="button", now=env.clock.now(), scope="alerts")

    assert error.value.search_run_id == first.search_run_id


async def test_US6_AS3_an_updates_check_reads_application_emails_only(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)
    env.add("linkedin-01")

    run_id = await env.check(scope="updates")

    assert env.gmail.queries == []  # no job-alert search
    assert case.id in await readings(env)
    assert (await the_check(env, run_id)).scope == "updates"


async def test_US6_AS3_an_alerts_check_does_not_read_application_emails(env: Env) -> None:  # noqa: F811
    add_case(env, case_named(load_applications(), "app-rejected-01"))
    env.add("linkedin-01")

    await env.check(scope="alerts")

    assert env.gmail.update_queries == []
    assert await readings(env) == {}
    assert "linkedin-01" in await read_ids(env)


async def test_US6_AS4_the_other_kind_is_left_unread_for_its_own_check(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    # an application email that arrives from a job-alert address
    moved = dataclasses.replace(case, date=IN_WINDOW, sender="LinkedIn <jobs-noreply@linkedin.com>")
    (env.mailbox / "messages" / f"{case.id}.eml").write_bytes(moved.raw())

    run_id = await env.check(scope="alerts")

    assert case.id not in await read_ids(env)
    assert await readings(env) == {}
    check = await the_check(env, run_id)
    assert check.emails_listed == check.emails_skipped + check.emails_read + check.emails_unreadable
    await env.check(scope="updates")
    assert case.id in await readings(env)


async def test_US6_AS4_an_alert_found_by_the_updates_search_is_left_unread(env: Env) -> None:  # noqa: F811
    env.add("linkedin-01")
    env.gmail.pages = [MessagePage(["linkedin-01"], None)]

    await env.check(scope="updates")

    assert "linkedin-01" not in await read_ids(env)
    async with env.sessions() as session:
        assert list(await session.scalars(select(ApplicationReadingRow))) == []


async def test_FR023_the_schedule_reads_both(env: Env) -> None:  # noqa: F811
    add_case(env, case_named(load_applications(), "app-rejected-01"))
    env.add("linkedin-01")

    run_id = await env.check(trigger="daily")

    assert (await the_check(env, run_id)).scope == "all"
    assert len(env.gmail.queries) == 1
    assert len(env.gmail.update_queries) == 1
    assert "linkedin-01" in await read_ids(env)
    assert "app-rejected-01" in await readings(env)


async def test_FR023_an_updates_check_does_not_delay_the_daily_check(env: Env) -> None:  # noqa: F811
    async with env.sessions() as session:
        before = (await ConnectionRepo(session).get()).last_check_started_at  # type: ignore[union-attr]

    await env.check(trigger="home", scope="updates")

    async with env.sessions() as session:
        assert (await ConnectionRepo(session).get()).last_check_started_at == before  # type: ignore[union-attr]
