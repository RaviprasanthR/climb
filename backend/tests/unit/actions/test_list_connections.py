"""008 T025: Mikasa reads the person's connection requests by ref, reason, status and dates, and
the post or posting's details, but never the recipient's name (002b FR-022; contracts/actions.md
``list_connections``). Real PostgreSQL, synthetic data."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tests.integration.connections.test_record_outside import NOW, POST, POSTING, record_outside
from tests.integration.connections.test_record_request import a_contact, a_job, record

from climb.actions.connections import ListConnectionsArgs, list_connections
from climb.actions.registry import build_catalogue
from climb.actions.spec import ActionContext, ReadResult


def test_the_read_is_registered_public_and_mirrors_the_list() -> None:
    spec = build_catalogue().get("list_connections")
    assert spec is not None
    assert (spec.kind, spec.private, spec.mirrors) == ("read", False, ("GET /connections",))


async def read(session: AsyncSession, **args: object) -> ReadResult:
    result = await list_connections(
        ActionContext(session=session, now=NOW),
        ListConnectionsArgs(**args),  # type: ignore[arg-type]
    )
    assert isinstance(result, ReadResult)
    return result


async def test_FR022_it_lists_every_kind_and_never_a_name(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        job_id = await a_job(session)
        priya = await a_contact(session, job_id, "Dana Fernandes")
        await record(session, job_id, contact_id=priya)
        await record_outside(session, recipient_name="Priya Rao", note="private words")
        await record_outside(
            session,
            reason="posting",
            source_link=POSTING,
            recipient_name="Sam Lee",
            source_title="Backend Engineer",
            source_company="Globex",
        )
        everything = await read(session)
        assert everything.total == 3
        text = str(everything.items)
        for secret in ("Dana Fernandes", "Priya Rao", "Sam Lee"):
            assert secret not in text
        by_reason = {item["reason"]: item for item in everything.items}
        assert by_reason["job"]["job"] == f"job:{job_id}"
        assert by_reason["post"]["link"] == POST
        assert by_reason["post"]["note"] == "private words"  # FR-013: the draft reads it here
        assert by_reason["posting"]["note"] is None
        assert (by_reason["posting"]["title"], by_reason["posting"]["company"]) == (
            "Backend Engineer",
            "Globex",
        )
        assert all(item["connection"].startswith("connection:") for item in everything.items)


async def test_it_filters_by_status_and_kind(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        await record_outside(session)
        await record_outside(
            session,
            reason="posting",
            source_link=POSTING,
            source_title="Backend Engineer",
            source_company="Globex",
        )
        assert (await read(session, kind="post")).total == 1
        assert (await read(session, kind="posting")).total == 1
        assert (await read(session, status="accepted")).total == 0
        assert (await read(session, status="pending")).total == 2
