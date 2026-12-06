"""007 T030 (FR-019, SC-008): the check looks at a remembered correction before the gate and the
reader, and stores the subject shape on every reading."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from email.utils import parseaddr

from tests.fixtures.application_emails import Case, load_applications
from tests.workflow.mail.test_check import Env, env, the_check  # noqa: F401 (the fixture)
from tests.workflow.mail.test_check_updates import (  # noqa: F401
    IN_WINDOW,
    add_case,
    case_named,
    no_http,
    readings,
)

from climb.mail.domain.mime import flatten_message
from climb.mail.domain.updates.read import read_update
from climb.mail.domain.updates.shape import subject_shape
from climb.mail.infra.models import MailCorrectionRow


def shape_of(case: Case) -> tuple[str, str]:
    """The sender address and subject shape the check will look the correction up by."""
    flat = flatten_message(dataclasses.replace(case, date=IN_WINDOW).raw())
    sender = parseaddr(case.sender)[1].lower()
    lines = [line.text for line in flat.lines]
    read = read_update(sender, case.subject, lines, datetime.now().astimezone())
    return sender, subject_shape(case.subject, read.company, read.role)


async def remember(env: Env, case: Case, answer: str) -> None:  # noqa: F811
    sender, shape = shape_of(case)
    async with env.sessions() as session:
        session.add(MailCorrectionRow(sender=sender, subject_shape=shape, answer=answer))
        await session.commit()


async def test_FR018_every_reading_keeps_its_subject_shape(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    add_case(env, case)

    await env.check()

    row = (await readings(env))[case.id]
    assert row.subject_shape == shape_of(case)[1]
    assert "<company>" in row.subject_shape


async def test_FR019_a_not_job_correction_drops_the_next_email_of_that_shape(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    await remember(env, case, "not_job")
    add_case(env, case)

    run_id = await env.check()

    assert await readings(env) == {}
    assert (await the_check(env, run_id)).dropped == 1


async def test_SC008_an_event_correction_replaces_the_readers_event(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    await remember(env, case, "assessment")
    add_case(env, case)

    await env.check()

    row = (await readings(env))[case.id]
    assert (row.event, row.read_by) == ("assessment", "correction")


async def test_SC008_another_sender_with_the_same_subject_is_not_corrected(env: Env) -> None:  # noqa: F811
    case = case_named(load_applications(), "app-rejected-01")
    await remember(env, case, "not_job")
    other = dataclasses.replace(case, id="other-sender", sender="Careers <jobs@example.org>")
    add_case(env, other)

    await env.check()

    assert (await readings(env))["other-sender"].event == "rejected"
