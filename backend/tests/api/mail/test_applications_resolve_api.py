"""007 T026 (FR-010, FR-015, US3-AS8): an email that waits is settled by the person: "This is the
job" applies it to the chosen job, "Add as new" is only for applied and rejected, Dismiss puts it
away. Synthetic data only."""

from __future__ import annotations

from tests.api.mail.test_applications_api import (  # noqa: F401 (the API environment)
    NOW,
    URL,
    Env,
    env,
    items,
)

from climb.mail.application.ports import ReadEmail
from climb.mail.domain.updates.read import ReadUpdate
from climb.mail_wiring import record_update
from climb.search.infra.models import JobRow
from climb.search.infra.repos import JobsRepo


async def add_job(env: Env, title: str, company: str = "Initech") -> str:  # noqa: F811
    async with env.sessions() as session:
        job = await JobsRepo(session).add(
            company_name=company,
            title=title,
            first_seen_at=NOW,
            last_seen_at=NOW,
            description="d",
            state="applied",
            applied_on=NOW.date(),
        )
        await session.commit()
        return str(job.id)


async def read(
    env: Env,  # noqa: F811
    message_id: str,
    event: str,
    role: str | None,
    company: str | None = "Initech",
) -> None:
    email = ReadEmail(
        message_id,
        "no-reply@icims.com",
        NOW,
        "read",
        "update:rules",
        [],
        [],
        update=ReadUpdate("update", event, company, role),  # type: ignore[arg-type]
        subject="Update on your application",
        site="icims",
    )
    async with env.sessions() as session:
        await record_update(session, email, None, NOW)  # type: ignore[arg-type]
        await session.commit()


async def waiting(env: Env) -> dict[str, object]:  # noqa: F811
    [row] = [i for i in await items(env) if i["change"] == "waiting"]
    return row


async def test_US3_AS8_the_person_picks_one_of_two_jobs_and_the_email_is_applied_to_it(
    env: Env,  # noqa: F811
) -> None:
    first = await add_job(env, "Backend Engineer")
    second = await add_job(env, "Backend Engineer II")
    await read(env, "m1", "rejected", "Backend Engineer")
    row = await waiting(env)
    assert row["reason"] == "two_jobs"
    assert {c["id"] for c in row["candidates"]} == {first, second}  # type: ignore[attr-defined]

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"job_id": second})

    assert response.status_code == 200
    async with env.sessions() as session:
        chosen = await session.get_one(JobRow, second, populate_existing=True)
        other = await session.get_one(JobRow, first, populate_existing=True)
    assert (chosen.outcome, other.outcome) == ("rejected", None)
    [settled] = [i for i in await items(env) if i["id"] == row["id"]]
    assert (settled["change"], settled["job_id"]) == ("outcome_set", second)
    undone = await env.client.post(f"{URL}/{row['id']}/undo")  # the person's choice is undoable
    assert undone.status_code == 200


async def test_FR010_a_job_that_is_not_a_candidate_is_refused(env: Env) -> None:  # noqa: F811
    await add_job(env, "Backend Engineer")
    await add_job(env, "Backend Engineer II")
    elsewhere = await add_job(env, "Chef", company="Hooli")
    await read(env, "m1", "rejected", "Backend Engineer")
    row = await waiting(env)

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"job_id": elsewhere})

    assert (response.status_code, response.json()["reason"]) == (422, "not_a_candidate")


async def test_FR015_no_job_found_the_person_picks_any_job_in_the_pipeline(
    env: Env,  # noqa: F811
) -> None:
    job_id = await add_job(env, "Backend Engineer", company="Initech Corp")
    await read(env, "m1", "interview", "Backend Engineer", company="Initech")
    row = await waiting(env)
    assert row["reason"] == "no_job"

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"job_id": job_id})

    assert response.status_code == 200
    [settled] = [i for i in await items(env) if i["id"] == row["id"]]
    assert settled["change"] == "round_added"


async def test_US3_AS8_add_as_new_is_for_applied_and_rejected_only(env: Env) -> None:  # noqa: F811
    await read(env, "m1", "interview", "Backend Engineer")
    row = await waiting(env)

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"add_as_new": True})

    assert (response.status_code, response.json()["reason"]) == (422, "cannot_create")
    assert (await waiting(env))["id"] == row["id"]  # still waiting


async def test_US3_AS8_a_rejection_that_matched_two_can_be_added_as_a_new_job(
    env: Env,  # noqa: F811
) -> None:
    await add_job(env, "Backend Engineer")
    await add_job(env, "Backend Engineer II")
    await read(env, "m1", "rejected", "Backend Engineer")
    row = await waiting(env)

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"add_as_new": True})

    assert response.status_code == 200
    async with env.sessions() as session:
        made = await session.get_one(JobRow, response.json()["job_id"])
    assert (made.company_name, made.state, made.outcome) == ("Initech", "applied", "rejected")


async def test_US3_AS6_the_person_can_apply_an_email_that_waited_as_closed_job(
    env: Env,  # noqa: F811
) -> None:
    job_id = await add_job(env, "Backend Engineer")
    await read(env, "m1", "rejected", "Backend Engineer")
    await read(env, "m2", "offer", "Backend Engineer")
    row = await waiting(env)
    assert row["reason"] == "closed_job"

    response = await env.client.post(f"{URL}/{row['id']}/resolve", json={"job_id": job_id})

    assert response.status_code == 200
    async with env.sessions() as session:
        job = await session.get_one(JobRow, job_id, populate_existing=True)
    assert job.outcome == "offer"


async def test_FR015_dismiss_puts_the_email_away_once(env: Env) -> None:  # noqa: F811
    await read(env, "m1", "interview", "Backend Engineer")
    row = await waiting(env)

    gone = await env.client.post(f"{URL}/{row['id']}/dismiss")
    again = await env.client.post(f"{URL}/{row['id']}/dismiss")

    assert gone.status_code == 204
    assert (again.status_code, again.json()["reason"]) == (409, "already_resolved")
    assert (await env.client.get(f"{URL}/notice")).json()["waiting"] == 0
    [dismissed] = await items(env)
    assert dismissed["change"] == "dismissed"
