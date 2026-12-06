"""007 T034: Mikasa's start_mail_check takes a scope (alerts or updates), says which mail it
checks, and answers a check that already runs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from climb.actions.risky_jobs import MailCheckArgs, _mail_target, start_mail_check
from climb.actions.spec import ActionContext, ActionError, ActionServices, Applied
from climb.mail.application.ports import CheckNotReadyError, CheckRunningError

NOW = datetime(2026, 11, 6, 9, tzinfo=UTC)


def context(start: Any) -> ActionContext:
    return ActionContext(MagicMock(), NOW, ActionServices(start_mail_check=start))


async def test_the_scope_is_passed_on_and_alerts_is_the_default() -> None:
    seen: list[tuple[bool, str]] = []

    async def start(now: datetime, reread: bool, scope: str) -> UUID:
        seen.append((reread, scope))
        return uuid4()

    assert MailCheckArgs().updates is False
    await start_mail_check(context(start), MailCheckArgs(updates=True))
    await start_mail_check(context(start), MailCheckArgs())

    assert seen == [(False, "updates"), (False, "alerts")]


async def test_the_answer_names_the_mail_that_is_checked() -> None:
    async def start(now: datetime, reread: bool, scope: str) -> UUID:
        return uuid4()

    updates = await start_mail_check(context(start), MailCheckArgs(updates=True))
    alerts = await start_mail_check(context(start), MailCheckArgs())

    assert isinstance(updates, Applied)
    assert isinstance(alerts, Applied)
    assert "application" in updates.summary
    assert "job-alert" in alerts.summary


async def test_a_check_that_already_runs_is_a_plain_answer() -> None:
    async def start(now: datetime, reread: bool, scope: str) -> UUID:
        raise CheckRunningError(uuid4())

    answer = await start_mail_check(context(start), MailCheckArgs(updates=True))

    assert isinstance(answer, ActionError)
    assert answer.reason == "check_running"


async def test_a_refusal_keeps_its_reason() -> None:
    async def start(now: datetime, reread: bool, scope: str) -> UUID:
        raise CheckNotReadyError("not_connected")

    answer = await start_mail_check(context(start), MailCheckArgs(updates=True))

    assert isinstance(answer, ActionError)
    assert answer.reason == "not_connected"


async def test_the_proposal_says_which_mail() -> None:
    target = await _mail_target(context(None), MailCheckArgs(updates=True))

    assert "application" in target["mail"]["label"]
