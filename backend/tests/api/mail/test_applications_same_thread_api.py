"""A reminder or reply of an email already put on a job goes to that job, even when its company is
read differently, instead of waiting as an email about a job not in the list. Same sender, same
subject once "Re:", "Fwd:" and "Reminder:" are taken off. Synthetic data only."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from tests.api.mail.test_applications_api import (  # noqa: F401 (the API environment)
    NOW,
    URL,
    Env,
    env,
    items,
)
from tests.api.mail.test_applications_resolve_api import add_job

from climb.mail.application.ports import ReadEmail
from climb.mail.domain.updates.read import ReadUpdate
from climb.mail_wiring import record_update
from climb.search.infra.models import InterviewRoundRow, JobRow

SUBJECT = "Next Round Interview Invitation : Acme<>Priya Rao; Backend Engineer | 3-6 Years"
SENDER = "team@acme.example"


async def read(
    env: Env,  # noqa: F811
    message_id: str,
    subject: str,
    sender: str = SENDER,
    event: str = "interview",
) -> None:
    email = ReadEmail(
        message_id,
        sender,
        NOW,
        "read",
        "update:ai",
        [],
        [],
        update=ReadUpdate("update", event, "Acme Client", "Backend Engineer | 3-6 Years", 2),  # type: ignore[arg-type]
        subject=subject,
        site="other",
    )
    async with env.sessions() as session:
        await record_update(session, email, None, NOW)  # type: ignore[arg-type]
        await session.commit()


async def by_message(env: Env, message_id: str) -> dict[str, object]:  # noqa: F811
    """m1 is the first email, any other id the later one (they differ by subject)."""
    rows = sorted(await items(env), key=lambda i: str(i["subject"]) != SUBJECT)
    return rows[0] if message_id == "m1" else rows[1]


async def put_first_email_on_the_job(env: Env) -> str:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer | 3-6 Years | Hybrid", company="Acme")
    await read(env, "m1", SUBJECT)
    first = await by_message(env, "m1")
    assert (first["change"], first["reason"]) == ("waiting", "no_job")
    resolved = await env.client.post(f"{URL}/{first['id']}/resolve", json={"job_id": job_id})
    assert resolved.status_code == 200
    return job_id


async def rounds(env: Env, job_id: str) -> int:  # noqa: F811
    async with env.sessions() as session:
        found = await session.scalars(
            select(InterviewRoundRow).where(InterviewRoundRow.job_id == UUID(job_id))
        )
        return len(found.all())


async def test_a_reminder_goes_to_the_job_the_first_email_was_put_on(env: Env) -> None:  # noqa: F811
    job_id = await put_first_email_on_the_job(env)

    await read(env, "m2", f"Reminder : {SUBJECT}")

    reminder = await by_message(env, "m2")
    assert (reminder["job_id"], reminder["change"]) == (job_id, "recorded")
    assert await rounds(env, job_id) == 1  # the same round 2, not a new one


async def test_a_reply_to_a_reminder_finds_the_job_too(env: Env) -> None:  # noqa: F811
    job_id = await put_first_email_on_the_job(env)

    await read(env, "m2", f"RE: reminder: {SUBJECT.upper()}")

    assert (await by_message(env, "m2"))["job_id"] == job_id


async def test_the_same_subject_from_another_sender_still_waits(env: Env) -> None:  # noqa: F811
    await put_first_email_on_the_job(env)

    await read(env, "m2", f"Reminder : {SUBJECT}", sender="jobs@globex.example")

    assert (await by_message(env, "m2"))["reason"] == "no_job"


async def test_an_email_whose_job_choice_was_undone_does_not_lead(env: Env) -> None:  # noqa: F811
    await put_first_email_on_the_job(env)
    first = await by_message(env, "m1")
    assert (await env.client.post(f"{URL}/{first['id']}/undo")).status_code == 200

    await read(env, "m2", f"Reminder : {SUBJECT}")

    assert (await by_message(env, "m2"))["reason"] == "no_job"


async def test_a_job_that_left_the_pipeline_does_not_lead(env: Env) -> None:  # noqa: F811
    job_id = await put_first_email_on_the_job(env)
    async with env.sessions() as session:
        job = await session.get_one(JobRow, job_id)
        job.state, job.applied_on = "explore", None
        await session.commit()

    await read(env, "m2", f"Reminder : {SUBJECT}")

    assert (await by_message(env, "m2"))["reason"] == "no_job"
