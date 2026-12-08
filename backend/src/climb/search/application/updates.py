"""An email about an application changes the job it is about (007 FR-009..FR-011, research R7).

``apply_update`` takes what one email says (an event, with the company and role it names) and
does the one change the event means. An ``applied`` email goes through 004's ``record_application``
unchanged. Any other event first finds its job (FR-010): the posting link or platform id, then the
company with a similar title, then the company alone when the email names no role and exactly one
of the person's pipeline jobs is there. Two matches, or none, wait for the person; the one
exception is a rejection for a job Climb never saw, which is recorded as a new job with that
outcome so the history is whole (Q5).

Each change keeps ``before`` and ``after`` (the outcome and the rounds it touched) so Undo can put
them back. Nothing here sends anything, opens a link or commits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Final, Literal, Protocol
from uuid import UUID

from climb.search.application.applications import (
    ApplicationInput,
    ApplicationStore,
    ChangedSinceError,
    KnownJob,
    _similar,
    fill_title,
    has_placeholder_title,
    record_application,
    title_of,
)
from climb.search.domain.dedup import SAME_POSTING_TITLE_MIN
from climb.search.domain.normalize import canonical_url

Event = Literal[
    "applied",
    "under_review",
    "assessment",
    "interview",
    "round_cleared",
    "rejected",
    "offer",
    "closed",
]
UpdateChange = Literal[
    "created",
    "moved",
    "matched",
    "left_for_person",
    "recorded",
    "round_added",
    "round_updated",
    "outcome_set",
    "waiting",
]
OUTCOME_OF: Final = {"rejected": "rejected", "offer": "offer", "closed": "closed"}
# FR-012: how far along an application an email says it is; an email never moves a job back
RANK: Final = {
    "applied": 0,
    "under_review": 1,
    "assessment": 2,
    "interview": 3,
    "round_cleared": 3,
    "rejected": 4,
    "offer": 4,
    "closed": 4,
}
PIPELINE: Final = ("applied", "inquired")
ROUND_KIND: Final = "other"


@dataclass(frozen=True, slots=True)
class JobUpdate:
    """What one email says about an application."""

    event: Event
    company: str | None
    role: str | None
    sent_on: date  # the email's own date: it dates the outcome
    round_number: int | None = None
    interview_at: datetime | None = None
    link: str | None = None
    ats_vendor: str | None = None
    requisition_id: str | None = None
    applied_via: str = "other_site"


@dataclass(frozen=True, slots=True)
class RoundInfo:
    id: UUID
    number: int
    state: str
    kind: str
    scheduled_at: datetime | None

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "number": self.number,
            "state": self.state,
            "kind": self.kind,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
        }


@dataclass(frozen=True, slots=True)
class UpdateOutcome:
    change: UpdateChange
    job_id: UUID | None
    reason: str | None = None  # why it waits: no_job, two_jobs, no_company
    candidates: tuple[tuple[UUID, str], ...] = ()
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)


class UpdatesStore(ApplicationStore, Protocol):
    async def rounds_of(self, job_id: UUID) -> list[RoundInfo]: ...

    async def add_round(
        self, job_id: UUID, scheduled_at: datetime | None, from_reading_id: UUID | None
    ) -> RoundInfo: ...

    async def set_round_state(self, round_id: UUID, state: str) -> None: ...

    async def set_round_time(self, round_id: UUID, scheduled_at: datetime | None) -> None: ...

    async def set_outcome(self, job_id: UUID, outcome: str | None, on: date | None) -> None: ...

    async def get_round(self, round_id: UUID) -> RoundInfo | None: ...

    async def round_has_content(self, round_id: UUID) -> bool:
        """Whether the person wrote anything on the round: questions or feedback."""
        ...

    async def delete_round(self, round_id: UUID) -> None: ...

    async def recorded_rank(self, job_id: UUID) -> int:
        """The highest step earlier emails recorded on the job (not undone), 0 when none."""
        ...


def _waiting(reason: str, candidates: tuple[tuple[UUID, str], ...] = ()) -> UpdateOutcome:
    return UpdateOutcome("waiting", None, reason, candidates)


async def find_job(store: UpdatesStore, update: JobUpdate) -> UpdateOutcome | KnownJob:
    """The one job the email is about, or why it waits (FR-010)."""
    canonical = canonical_url(update.link) if update.link else None
    exact = await store.find_exact(canonical, update.ats_vendor, update.requisition_id)
    if exact is not None and exact.state in PIPELINE:
        return exact
    if update.company is None:
        return _waiting("no_company")
    mine = [job for job in await store.jobs_of_company(update.company) if job.state in PIPELINE]
    if update.role:
        strong = [
            job
            for job in mine
            if has_placeholder_title(job)
            or _similar(update.role, job.title) >= SAME_POSTING_TITLE_MIN
        ]
    else:
        strong = [job for job in mine if job.outcome is None]
    if len(strong) == 1:
        return strong[0]
    if len(strong) > 1:  # never pick one silently
        return _waiting("two_jobs", tuple((job.id, job.title) for job in strong))
    return _waiting("no_job")


def _open(rounds: list[RoundInfo]) -> RoundInfo | None:
    """The round still to happen: the highest numbered one that is scheduled."""
    scheduled = [r for r in rounds if r.state == "scheduled"]
    return max(scheduled, key=lambda r: r.number) if scheduled else None


def _job_fields(job: KnownJob) -> dict[str, Any]:
    return {
        "outcome": job.outcome,
        "outcome_on": job.outcome_on.isoformat() if job.outcome_on else None,
    }


async def apply_update(
    store: UpdatesStore,
    update: JobUpdate,
    now: datetime,
    reading_id: UUID | None = None,
    thread_job: KnownJob | None = None,
) -> UpdateOutcome:
    """``thread_job`` is the job an earlier email of the same thread was put on: a reminder or a
    reply whose company or role reads differently still belongs to it."""
    if update.event == "applied":
        return await _applied(store, update, now)
    found = await find_job(store, update)
    if (
        isinstance(found, UpdateOutcome)
        and found.reason in ("no_job", "no_company")
        and thread_job is not None
        and thread_job.state in PIPELINE
    ):
        found = thread_job
    if isinstance(found, UpdateOutcome):
        if update.event == "rejected" and found.reason == "no_job" and update.company:
            return await _rejected_new_job(store, update, now)
        return found
    return await apply_to_job(store, found, update, reading_id)


async def apply_to_job(
    store: UpdatesStore,
    job: KnownJob,
    update: JobUpdate,
    reading_id: UUID | None = None,
    *,
    forced: bool = False,
) -> UpdateOutcome:
    """The change one email means for a job already chosen. ``forced`` is the person's own choice
    of this job for an email that waited, so the order and the outcome do not hold it back."""
    before = _job_fields(job)
    rounds = await store.rounds_of(job.id)
    await fill_title(store, job, update.role)
    if not forced:
        if job.outcome is not None:
            if OUTCOME_OF.get(update.event) == job.outcome:
                return UpdateOutcome("recorded", job.id)
            return _waiting("closed_job", ((job.id, job.title),))
        have = 3 if rounds else await store.recorded_rank(job.id)
        if RANK[update.event] < have:
            return UpdateOutcome("recorded", job.id, reason="earlier_step")
    touched: list[RoundInfo] = []
    added: list[RoundInfo] = []
    outcome: str | None = None
    change: UpdateChange = "recorded"

    if update.event == "interview":
        open_round = _open(rounds)
        newer = update.round_number is not None and update.round_number > max(
            (r.number for r in rounds), default=0
        )
        if open_round is None or newer:
            added.append(await store.add_round(job.id, update.interview_at, reading_id))
            change = "round_added"
        elif update.interview_at not in (None, open_round.scheduled_at):
            # the same interview with a new time (FR-016); a reminder or a calendar mail with the
            # time we have, or with none, changes nothing
            await store.set_round_time(open_round.id, update.interview_at)
            touched.append(open_round)
            change = "round_updated"
    elif update.event == "round_cleared":
        if (open_round := _open(rounds)) is not None:
            await store.set_round_state(open_round.id, "cleared")
            touched.append(open_round)
        added.append(await store.add_round(job.id, update.interview_at, reading_id))
        change = "round_added"
    elif update.event in OUTCOME_OF:
        outcome = OUTCOME_OF[update.event]
        if (open_round := _open(rounds)) is not None and update.event != "closed":
            await store.set_round_state(
                open_round.id, "failed" if update.event == "rejected" else "cleared"
            )
            touched.append(open_round)
        await store.set_outcome(job.id, outcome, update.sent_on)
        change = "outcome_set"

    after_job = await store.get(job.id)
    assert after_job is not None
    now_rounds = {r.id: r for r in await store.rounds_of(job.id)}
    return UpdateOutcome(
        change,
        job.id,
        before={**before, "rounds": [r.snapshot() for r in touched], "added_rounds": []},
        after={
            **_job_fields(after_job),
            "rounds": [now_rounds[r.id].snapshot() for r in touched],
            "added_rounds": [str(r.id) for r in added],
        },
    )


async def _applied(store: UpdatesStore, update: JobUpdate, now: datetime) -> UpdateOutcome:
    if update.company is None:
        return _waiting("no_company")
    result = await record_application(
        store,
        ApplicationInput(
            company=update.company,
            title=update.role,
            place=None,
            applied_on=update.sent_on,
            applied_via=update.applied_via,
            link=update.link,
            ats_vendor=update.ats_vendor,
            requisition_id=update.requisition_id,
        ),
        now,
    )
    return UpdateOutcome(
        result.change, result.job_id, candidates=result.candidates, before=result.before
    )


async def _rejected_new_job(store: UpdatesStore, update: JobUpdate, now: datetime) -> UpdateOutcome:
    """A rejection for a job Climb never saw: it is recorded, so the history is whole (Q5)."""
    assert update.company is not None
    data = ApplicationInput(
        company=update.company,
        title=update.role,
        place=None,
        applied_on=update.sent_on,
        applied_via=update.applied_via,
    )
    job_id = await store.create_applied(data, title_of(data), now)
    await store.set_outcome(job_id, "rejected", update.sent_on)
    return UpdateOutcome(
        "created",
        job_id,
        before={},
        after={"outcome": "rejected", "outcome_on": update.sent_on.isoformat()},
    )


class CannotCreateError(Exception):
    """The email cannot make a job: only an application or a rejection with a company can (Q5)."""


async def resolve_update(
    store: UpdatesStore,
    update: JobUpdate,
    job_id: UUID | None,
    now: datetime,
    reading_id: UUID | None,
) -> UpdateOutcome:
    """The person's answer for an email that waited: the job it is about, or ``None`` to add it as
    a new job. Their choice is not held back by the order of steps or by an outcome (FR-015)."""
    if job_id is not None:
        job = await store.get(job_id)
        if job is None:
            raise LookupError(str(job_id))
        return await apply_to_job(store, job, update, reading_id, forced=True)
    if update.company is None or update.event not in ("applied", "rejected"):
        raise CannotCreateError(update.event)
    if update.event == "rejected":
        return await _rejected_new_job(store, update, now)
    data = ApplicationInput(
        company=update.company,
        title=update.role,
        place=None,
        applied_on=update.sent_on,
        applied_via=update.applied_via,
    )
    return UpdateOutcome("created", await store.create_applied(data, title_of(data), now))


class UpdateChangedSinceError(ChangedSinceError):
    """The job or a round changed after the email was applied; ``field`` says which."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


async def undo_update(
    store: UpdatesStore, change: str, job_id: UUID, before: dict[str, Any], after: dict[str, Any]
) -> None:
    """Put the job back as it was before the email (FR-013, R8). Allowed while the job still
    equals ``after`` for the fields the email touched; otherwise it says which one changed
    (``outcome`` or ``round``). Does not commit.

    It restores the outcome and the rounds' states, deletes a round the email added only while it
    has no questions or feedback, and removes a job the email created only while nothing was
    added to it."""
    job = await store.get(job_id)
    if job is None:
        return  # deleted since: nothing to put back
    if change == "created":  # a job made from a rejection for a job never seen (Q5)
        if job.outcome != after.get("outcome") or await store.has_work(job_id):
            raise UpdateChangedSinceError(
                "outcome" if job.outcome != after.get("outcome") else "round"
            )
        await store.remove(job_id)
        return
    if change == "outcome_set" and (
        job.outcome != after.get("outcome")
        or (job.outcome_on.isoformat() if job.outcome_on else None) != after.get("outcome_on")
    ):
        raise UpdateChangedSinceError("outcome")
    touched = {r["id"]: r for r in after.get("rounds", [])}
    for round_id, expected in touched.items():
        found = await store.get_round(UUID(round_id))
        if found is None or found.state != expected["state"]:
            raise UpdateChangedSinceError("round")
        if (
            change == "round_updated"
            and found.snapshot()["scheduled_at"] != expected["scheduled_at"]
        ):
            raise UpdateChangedSinceError("round")
    added = [UUID(i) for i in after.get("added_rounds", [])]
    for round_id in added:
        found = await store.get_round(round_id)
        if found is not None and (
            found.state != "scheduled" or await store.round_has_content(round_id)
        ):
            raise UpdateChangedSinceError("round")
    for round_id in added:
        await store.delete_round(round_id)
    for was in before.get("rounds", []):
        await store.set_round_state(UUID(was["id"]), was["state"])
        if change == "round_updated":
            at = was["scheduled_at"]
            await store.set_round_time(UUID(was["id"]), datetime.fromisoformat(at) if at else None)
    if change == "outcome_set":
        on = before.get("outcome_on")
        await store.set_outcome(
            job_id, before.get("outcome"), date.fromisoformat(on) if on else None
        )
