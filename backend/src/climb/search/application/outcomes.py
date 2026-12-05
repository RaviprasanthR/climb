"""How an application ended, set by hand (007 Q1, FR-011): rejected, offer or closed.

The outcome is a field of the job, not a stage: the job stays in the pipeline with it shown in the
status column. Only a job in the pipeline (applied or inquired) can have one. The mail tracker
sets the same field when an email says so; this is the person's own way. Does not commit.
"""

from __future__ import annotations

from datetime import date
from typing import Final, Protocol
from uuid import UUID

from climb.search.application.pipeline import (
    JobNotFoundError,
    PipelineRuleError,
    check_pipeline_date,
)
from climb.search.domain.job_state import JobState

OUTCOMES: Final = ("rejected", "offer", "closed")
PIPELINE: Final = (JobState.applied, JobState.inquired)


class OutcomeStore(Protocol):
    async def state_of(self, job_id: UUID) -> JobState | None: ...

    async def outcome_of(self, job_id: UUID) -> tuple[str | None, date | None]: ...

    async def set_outcome(self, job_id: UUID, outcome: str | None, on: date | None) -> None: ...


async def _in_pipeline(store: OutcomeStore, job_id: UUID) -> None:
    state = await store.state_of(job_id)
    if state is None:
        raise JobNotFoundError(str(job_id))
    if state not in PIPELINE:
        raise PipelineRuleError(
            "not_in_pipeline",
            "This job is not in your pipeline. Mark it applied or inquired first.",
        )


async def set_outcome(
    store: OutcomeStore,
    job_id: UUID,
    outcome: str,
    *,
    today: date,
    outcome_on: date | None = None,
) -> tuple[str, date]:
    """The outcome and its day (today unless given; the same date rules as an application)."""
    if outcome not in OUTCOMES:
        raise ValueError(f"The outcome is one of {', '.join(OUTCOMES)}.")
    await _in_pipeline(store, job_id)
    day = outcome_on or today
    check_pipeline_date(day, today)
    await store.set_outcome(job_id, outcome, day)
    return outcome, day


async def clear_outcome(store: OutcomeStore, job_id: UUID) -> None:
    await _in_pipeline(store, job_id)
    if (await store.outcome_of(job_id))[0] is None:
        raise PipelineRuleError("no_outcome", "This job has no outcome to clear.")
    await store.set_outcome(job_id, None, None)
