"""008 T009/T013: telling Mikasa about a request for a post or a posting (US1 AS5, US2 AS4,
FR-007, contracts/actions.md). The real catalogue on real Postgres. Nothing is sent."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.connections.test_record_outside import NOW, POST, POSTING
from tests.integration.connections.test_record_request import requests

from climb.actions.connections import OutsideRequestArgs
from climb.actions.registry import build_catalogue
from climb.actions.spec import ActionContext, ActionError, ActionSpec, Applied, ChangeView


def spec() -> ActionSpec:
    found = build_catalogue().get("record_outside_connection_request")
    assert found is not None
    return found


def test_the_action_is_registered_small_and_mirrors_the_endpoint() -> None:
    assert (spec().kind, spec().mirrors) == ("small", ("POST /connections",))


def test_the_arguments_are_flat_and_name_a_reason() -> None:
    args = OutsideRequestArgs(reason="post", source_link=POST, recipient_name="Priya Rao")
    assert args.note is None
    with pytest.raises(ValidationError):
        OutsideRequestArgs(reason="job", source_link=POST, recipient_name="Priya Rao")  # type: ignore[arg-type]


async def run(session: AsyncSession, **args: object) -> Applied | ActionError:
    fields: dict[str, object] = {"reason": "post", "source_link": POST, "recipient_name": "Priya"}
    return await spec().handler(
        ActionContext(session=session, now=NOW),
        OutsideRequestArgs(**(fields | args)),  # type: ignore[arg-type]
    )


async def test_US1_AS5_mikasa_records_a_post_request_and_undo_removes_it(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        done = await run(session, recipient_name="Priya Rao", note="hiring post")
        assert isinstance(done, Applied)
        assert (done.target_kind, done.after) == ("connection", {"status": "pending"})
        await session.commit()
        [row] = await requests(session)
        assert (row.reason, row.contact_name, row.job_id) == ("post", "Priya Rao", None)
        change = ChangeView(done.target_kind, done.target_id, done.before, done.after, [])
        await spec().undo(ActionContext(session=session, now=NOW + timedelta(days=1)), change)
        await session.commit()
        assert await requests(session) == []


async def test_US2_AS4_a_posting_needs_title_and_company(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        refused = await run(session, reason="posting", source_link=POSTING)
        assert isinstance(refused, ActionError)
        assert refused.reason == "missing_field"
        ok = await run(
            session,
            reason="posting",
            source_link=POSTING,
            source_title="Backend Engineer",
            source_company="Globex",
        )
        assert isinstance(ok, Applied)


async def test_FR005_a_repeat_is_refused_with_already_recorded(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        assert isinstance(await run(session), Applied)
        again = await run(session)
        assert isinstance(again, ActionError)
        assert again.reason == "already_recorded"
