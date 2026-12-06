# ruff: noqa: F811  (the imported `env` fixture is the one the tests below ask for)
"""005 T033 (SC-007, constitution VIII): after the Gmail account is connected, the refresh
token (nor the Google client secret) is in the database, the logs, any API answer or anything the
AI is sent. Only ``secrets/gmail.json`` holds them. Fake Google, real database, synthetic values."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from sqlalchemy import text
from tests.api.mail.test_connection_api import CLIENT_SECRET, Env, connect, env, save_credentials  # noqa: F401
from tests.fakes.google import ACCESS

SRC = Path(__file__).resolve().parents[3] / "src" / "climb"
JOB_TOKEN = "1//0g-synthetic-job-search-token-0002"
SECRETS = (JOB_TOKEN, CLIENT_SECRET, ACCESS)


def leaked(text_: str) -> list[str]:
    return [value for value in SECRETS if value in text_]


async def connect_once(env: Env) -> list[str]:
    """Connect the account; return every answer the API gave on the way (bodies and headers)."""
    await save_credentials(env)
    env.google.refresh_token = JOB_TOKEN
    done = await connect(env)
    return [done.text + str(dict(done.headers))]


async def test_SC007_no_token_is_in_the_database(env: Env) -> None:
    await connect_once(env)

    async with env.sessions() as session:
        tables = list(
            await session.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'app'"))
        )
        dump = ""
        for table in tables:
            rows = await session.execute(text(f'SELECT * FROM app."{table}"'))
            dump += "\n".join(str(tuple(row)) for row in rows)
    assert dump  # the dump really read something
    assert leaked(dump) == []


async def test_SC007_no_api_answer_carries_a_token(env: Env) -> None:
    answers = await connect_once(env)

    for path in ("/api/v1/mail/connection", "/api/v1/mail/credentials"):
        shown = await env.client.get(path)
        answers.append(shown.text + str(dict(shown.headers)))
    answers.append((await env.client.delete("/api/v1/mail/connection")).text)

    assert leaked("\n".join(answers)) == []


async def test_SC007_no_log_line_carries_a_token(
    env: Env, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    await connect_once(env)
    await env.client.delete("/api/v1/mail/connection")

    assert caplog.records  # something was logged, so the check is not vacuous
    assert leaked(caplog.text + "".join(str(r.args) for r in caplog.records)) == []


async def test_SC007_the_token_lives_only_in_the_secrets_file(env: Env) -> None:
    await connect_once(env)

    assert env.secrets.read().refresh_token == JOB_TOKEN


def test_SC007_nothing_that_talks_to_the_ai_can_read_a_token() -> None:
    """The AI is only ever sent job, profile and mail text built by the modules below, so none of
    them may touch the token store: only mail's own Google code reads a refresh token."""
    readers = sorted(
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if "refresh_token" in path.read_text(encoding="utf-8")
    )
    assert all(
        name.startswith("mail/") or name == "platform/security/logging.py" for name in readers
    ), readers
    for folder in ("assistant", "drafts", "prompts", "platform/llm", "search"):
        assert not any(name.startswith(folder) for name in readers), (folder, readers)
