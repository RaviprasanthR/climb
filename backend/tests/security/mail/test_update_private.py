"""007 T015 (FR-002, FR-008, FR-021): reading application emails by wording keeps nothing private.

After a check over the synthetic corpus, no table holds Jane Doe's name, address, phone, resume
file name or screening answers, no look-alike's subject is stored, no AI request carries any of
them, and nothing in the updates reader can open a link."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

from sqlalchemy import select, text
from tests.fixtures.application_emails import Case, load_applications, load_lookalikes
from tests.workflow.mail.test_check import Env, env  # noqa: F401 (the mail check fixture)
from tests.workflow.mail.test_check_updates import add_case, case_named, no_http  # noqa: F401

import climb.mail.domain.updates as updates_package
import climb.prompts as climb_prompts
from climb.mail.infra.models import ApplicationReadingRow
from climb.mail.workflow.ai_read import MailAiDeps
from climb.platform.llm.fake import FakeLlm
from climb.platform.llm.prompts import PromptRegistry

PRIVATE = (
    "Jane Doe",
    "jane.doe@example.invalid",
    "90000 00000",
    "jane_doe_resume.pdf",
    "30 days",
    "15 LPA",
)
HTTP_CLIENTS = re.compile(
    r"^\s*(?:import|from)\s+(?:httpx|requests|urllib|aiohttp|http\.client)\b", re.M
)


def with_personal_part(case: Case) -> Case:
    """An email the rules cannot place (so the AI is asked), with the person's own data below."""
    body = case_named(load_applications(), "app-personal-01").body.split("\n\n", 1)[1]
    return dataclasses.replace(
        case,
        id="private-unsure-01",
        subject="Your application",
        body="Hello,\n\nThere is news about your application.\n\n" + body.split("\n\n", 1)[1],
    )


async def dump(env: Env) -> str:  # noqa: F811
    async with env.sessions() as session:
        tables = list(
            await session.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'app'"))
        )
        out = ""
        for table in tables:
            rows = await session.execute(text(f'SELECT * FROM app."{table}"'))
            out += "\n".join(str(tuple(row)) for row in rows)
    return out


async def test_FR008_no_private_value_is_stored_or_sent_to_the_ai(env: Env) -> None:  # noqa: F811
    llm = FakeLlm(by_task={"read_application_email": [{"kind": "unsure"}] * 5})
    prompts = PromptRegistry(Path(climb_prompts.__file__).parent)
    env.deps = dataclasses.replace(
        env.deps, ai=MailAiDeps(sessions=env.sessions, llm=llm, prompts=prompts, provider="fake")
    )
    applications = load_applications()
    for case in [c for c in applications if c.extras.get("personal")][:6]:
        add_case(env, case)
    add_case(env, with_personal_part(case_named(applications, "app-personal-01")))

    await env.check()

    stored = await dump(env)
    assert [v for v in PRIVATE if v in stored] == []
    assert llm.calls, "the unsure email should have reached the AI"
    sent = "\n".join(str(call.prompt) for call in llm.calls)
    assert [v for v in PRIVATE if v in sent] == []


async def test_FR002_a_look_alike_leaves_no_subject_behind(env: Env) -> None:  # noqa: F811
    lookalikes = [c for c in load_lookalikes() if c.expected["kind"] == "not_job"][:40]
    for case in lookalikes:
        add_case(env, case)

    await env.check()

    stored = await dump(env)
    async with env.sessions() as session:
        kept = set(await session.scalars(select(ApplicationReadingRow.provider_message_id)))
    dropped = [c for c in lookalikes if c.id not in kept]
    assert dropped
    assert [c.subject for c in dropped if c.subject in stored] == []


async def test_FR008_a_stored_subject_is_one_clean_line_of_at_most_200(env: Env) -> None:  # noqa: F811
    case = dataclasses.replace(
        case_named(load_applications(), "app-rejected-01"),
        subject="RE:  Fwd: Update on your application  to Cyberdyne " + "x" * 300,
    )
    add_case(env, case)

    await env.check()

    async with env.sessions() as session:
        subject = await session.scalar(text("SELECT subject FROM app.application_readings"))
    assert subject is not None
    assert len(subject) <= 200
    assert subject.startswith("Update on your application to Cyberdyne")


def test_FR021_the_updates_reader_imports_no_http_client() -> None:
    folder = Path(updates_package.__file__).parent
    offenders = [p.name for p in folder.glob("*.py") if HTTP_CLIENTS.search(p.read_text("utf-8"))]
    assert offenders == []
