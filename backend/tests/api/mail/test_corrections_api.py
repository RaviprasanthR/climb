"""007 T031 (FR-018, FR-019, US4-AS1..3): a correction undoes the wrong change, applies the right
one and is remembered for the sender and subject shape. Synthetic data only."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from tests.api.mail.test_applications_api import (  # noqa: F401 (the API environment)
    NOW,
    URL,
    Env,
    env,
    items,
)
from tests.api.mail.test_applications_resolve_api import add_job, read, waiting

from climb.mail.infra.models import ApplicationReadingRow, MailCorrectionRow
from climb.search.infra.models import JobRow

CORRECTIONS = "/api/v1/mail/corrections"


async def the_job(env: Env, job_id: str) -> JobRow:  # noqa: F811
    async with env.sessions() as session:
        return await session.get_one(JobRow, job_id, populate_existing=True)


async def correct(env: Env, reading_id: object, answer: str):  # type: ignore[no-untyped-def]  # noqa: F811
    return await env.client.post(f"{URL}/{reading_id}/correct", json={"answer": answer})


async def rejected_reading(env: Env) -> tuple[str, dict[str, object]]:  # noqa: F811
    job_id = await add_job(env, "Backend Engineer")
    await read(env, "m1", "rejected", "Backend Engineer")
    [row] = [i for i in await items(env) if i["change"] == "outcome_set"]
    return job_id, row


async def test_US4_AS1_it_was_something_else_undoes_applies_and_remembers(env: Env) -> None:  # noqa: F811
    job_id, row = await rejected_reading(env)

    response = await correct(env, row["id"], "interview")

    assert response.status_code == 200
    body = response.json()
    assert body["undone"] is True
    assert body["change"] == "round_added"  # and the interview it really was is applied
    job = await the_job(env, job_id)
    assert job.outcome is None  # the rejection is undone
    async with env.sessions() as session:
        [saved] = list(await session.scalars(select(MailCorrectionRow)))
        old = await session.get_one(ApplicationReadingRow, row["id"])
        new = await session.get_one(ApplicationReadingRow, body["new_reading_id"])
    assert (saved.sender, saved.answer) == ("no-reply@icims.com", "interview")
    assert old.undone_at is not None
    assert (new.event, new.read_by, new.job_id) == ("interview", "correction", job.id)


async def test_US4_AS2_not_a_job_email_undoes_and_applies_nothing(env: Env) -> None:  # noqa: F811
    job_id, row = await rejected_reading(env)

    response = await correct(env, row["id"], "not_job")

    assert response.status_code == 200
    assert response.json()["new_reading_id"] is None
    assert response.json()["undone"] is True
    assert (await the_job(env, job_id)).outcome is None
    async with env.sessions() as session:
        assert [c.answer for c in await session.scalars(select(MailCorrectionRow))] == ["not_job"]


async def test_FR018_a_job_changed_since_refuses_and_saves_nothing(env: Env) -> None:  # noqa: F811
    job_id, row = await rejected_reading(env)
    async with env.sessions() as session:
        (await session.get_one(JobRow, job_id)).outcome = "offer"
        await session.commit()

    response = await correct(env, row["id"], "not_job")

    assert response.status_code == 409
    assert response.json()["reason"] == "changed_since"
    async with env.sessions() as session:
        assert list(await session.scalars(select(MailCorrectionRow))) == []


async def test_US4_AS3_after_seven_days_only_the_correction_is_saved(env: Env) -> None:  # noqa: F811
    job_id, row = await rejected_reading(env)
    env.clock.advance(timedelta(days=8))

    response = await correct(env, row["id"], "not_job")

    assert response.status_code == 200
    assert response.json() == {"new_reading_id": None, "change": None, "undone": False}
    assert (await the_job(env, job_id)).outcome == "rejected"
    async with env.sessions() as session:
        assert len(list(await session.scalars(select(MailCorrectionRow)))) == 1


async def test_FR019_an_email_that_waits_is_dismissed_by_a_correction(env: Env) -> None:  # noqa: F811
    await read(env, "m1", "interview", "Backend Engineer")  # no such job: it waits
    row = await waiting(env)

    response = await correct(env, row["id"], "not_job")

    assert response.status_code == 200
    assert response.json()["undone"] is False
    assert next(i for i in await items(env) if i["id"] == row["id"])["change"] == "dismissed"


async def test_FR019_corrections_are_listed_and_removed(env: Env) -> None:  # noqa: F811
    _, row = await rejected_reading(env)
    await correct(env, row["id"], "not_job")

    [listed] = (await env.client.get(CORRECTIONS)).json()
    assert (listed["sender"], listed["answer"]) == ("no-reply@icims.com", "not_job")
    assert (await env.client.delete(f"{CORRECTIONS}/{listed['id']}")).status_code == 204
    assert (await env.client.get(CORRECTIONS)).json() == []
    assert (await env.client.delete(f"{CORRECTIONS}/{listed['id']}")).status_code == 404


async def test_FR018_an_unknown_reading_is_not_found_and_a_bad_answer_refused(
    env: Env,  # noqa: F811
) -> None:
    missing = "00000000-0000-4000-8000-000000000000"
    assert (await correct(env, missing, "not_job")).status_code == 404
    assert (await correct(env, missing, "banana")).status_code == 422
