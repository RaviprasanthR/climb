"""007 T036 (FR-020, US5-AS1): a check keeps its outcome counts: emails dropped as not about an
application, jobs changed and emails waiting for the person. The search run shows them."""

from __future__ import annotations

import dataclasses

from tests.fixtures.application_emails import load_applications, load_lookalikes
from tests.workflow.mail.test_check import Env, env, the_check  # noqa: F401
from tests.workflow.mail.test_check_updates import (  # noqa: F401
    IN_WINDOW,
    add_case,
    case_named,
    no_http,
)

from climb.mail_wiring import mail_run_details


async def test_FR020_a_check_counts_dropped_applied_and_waiting(env: Env) -> None:  # noqa: F811
    add_case(env, case_named(load_applications(), "app-rejected-01"))  # a job it creates
    add_case(env, case_named(load_applications(), "app-interview-01"))  # no such job: it waits
    look_alike = dataclasses.replace(load_lookalikes()[0], date=IN_WINDOW)
    (env.mailbox / "messages" / f"{look_alike.id}.eml").write_bytes(look_alike.raw())

    run_id = await env.check(scope="updates")

    check = await the_check(env, run_id)
    assert (check.dropped, check.updates_applied, check.updates_waiting) == (1, 1, 1)
    async with env.sessions() as session:
        details = await mail_run_details(session, run_id)
    assert details is not None
    assert (details.scope, details.dropped, details.updates_applied, details.updates_waiting) == (
        "updates",
        1,
        1,
        1,
    )


async def test_FR020_a_check_that_found_nothing_counts_zero(env: Env) -> None:  # noqa: F811
    run_id = await env.check(scope="updates")

    check = await the_check(env, run_id)
    assert (check.dropped, check.updates_applied, check.updates_waiting) == (0, 0, 0)
