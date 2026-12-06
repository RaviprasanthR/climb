"""007 T017: Mikasa's set_outcome and clear_outcome do what the endpoints do, with Undo."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.actions.job_changes import (
    JobArgs,
    SetOutcomeArgs,
    clear_outcome_action,
    put_outcome_back,
    set_outcome_action,
)
from climb.actions.registry import build_catalogue
from climb.actions.spec import ActionContext, ActionError, Applied, ChangeView
from climb.search.infra.repos import CompaniesRepo, JobsRepo

NOW = datetime(2026, 11, 6, 9, tzinfo=UTC)


async def applied_job(sessions: async_sessionmaker[AsyncSession], state: str = "applied") -> UUID:
    async with sessions() as session:
        company = await CompaniesRepo(session).add(
            name="Acme", origin="user", resolution="verified"
        )
        job = await JobsRepo(session).add(
            company_id=company.id,
            company_name="Acme",
            title="Backend Engineer",
            first_seen_at=NOW,
            last_seen_at=NOW,
            description="d",
            state=state,
            applied_on=NOW.date() if state == "applied" else None,
        )
        await session.commit()
        return job.id


def test_the_actions_mirror_the_endpoints() -> None:
    catalogue = build_catalogue()
    assert catalogue.get("set_outcome").mirrors == ("PUT /jobs/{job_id}/outcome",)  # type: ignore[union-attr]
    assert catalogue.get("clear_outcome").mirrors == ("DELETE /jobs/{job_id}/outcome",)  # type: ignore[union-attr]


async def test_Q1_set_outcome_records_before_and_after_and_undo_puts_it_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    job_id = await applied_job(sessions)
    async with sessions() as session:
        ctx = ActionContext(session=session, now=NOW)

        done = await set_outcome_action(
            ctx,
            SetOutcomeArgs(job=f"job:{job_id}", outcome="rejected", outcome_on=date(2026, 11, 2)),
        )

        assert isinstance(done, Applied)
        assert done.before == {"outcome": None, "outcome_on": None}
        assert done.after == {"outcome": "rejected", "outcome_on": "2026-11-02"}
        change = ChangeView("job", job_id, done.before, done.after, [])
        await put_outcome_back(ctx, change)
        assert await JobsRepo(session).outcome_of(job_id) == (None, None)


async def test_Q1_clear_outcome_needs_one_and_a_job_in_the_pipeline(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    job_id = await applied_job(sessions)
    outside = await applied_job_outside(sessions)
    async with sessions() as session:
        ctx = ActionContext(session=session, now=NOW)

        none_yet = await clear_outcome_action(ctx, JobArgs(job=f"job:{job_id}"))
        refused = await set_outcome_action(
            ctx, SetOutcomeArgs(job=f"job:{outside}", outcome="offer")
        )
        await set_outcome_action(ctx, SetOutcomeArgs(job=f"job:{job_id}", outcome="offer"))
        cleared = await clear_outcome_action(ctx, JobArgs(job=f"job:{job_id}"))

    assert isinstance(none_yet, ActionError)
    assert none_yet.reason == "no_outcome"
    assert isinstance(refused, ActionError)
    assert refused.reason == "not_in_pipeline"
    assert isinstance(cleared, Applied)
    assert cleared.after == {"outcome": None, "outcome_on": None}


async def applied_job_outside(sessions: async_sessionmaker[AsyncSession]) -> UUID:
    async with sessions() as session:
        company = await CompaniesRepo(session).add(
            name="Initech", origin="user", resolution="verified"
        )
        job = await JobsRepo(session).add(
            company_id=company.id,
            company_name="Initech",
            title="Data Engineer",
            first_seen_at=NOW,
            last_seen_at=NOW,
            description="d",
            state="explore",
        )
        await session.commit()
        return job.id
