"""Applications a mail check recorded from confirmation emails (004 contracts/rest-api.md):
the list, the Home notice, Undo for 7 days, and choosing the job when two could match."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.mail.application.ports import (
    AlreadyResolvedError,
    ApplicationsPort,
    CannotCorrectError,
    CannotCreateError,
    NotACandidateError,
    ReadingChangedSinceError,
    ReadingNotFoundError,
    UndoExpiredError,
)
from climb.mail.infra.models import ApplicationReadingRow
from climb.mail.infra.repos import ApplicationReadingsRepo
from climb.platform.clock import ClockPort
from climb.platform.web.problems import ProblemError


@dataclass(frozen=True)
class ApplicationsApiDeps:
    sessions: async_sessionmaker[AsyncSession]
    applications: ApplicationsPort
    clock: ClockPort


class CandidateOut(BaseModel):
    id: UUID
    title: str


class ApplicationOut(BaseModel):
    id: UUID
    platform: str
    company: str | None
    title: str | None
    applied_on: date | None
    change: str
    job_id: UUID | None
    candidates: list[CandidateOut]  # for a waiting email: the jobs it could be
    undo_until: datetime
    undone: bool
    received_at: datetime
    # 007: what the email said, why it waits, and where it came from
    event: str | None = None
    reason: str | None = None
    round_number: int | None = None
    interview_at: datetime | None = None
    outcome: str | None = None  # the outcome this email set on the job
    sender: str | None = None
    subject: str | None = None
    subject_shape: str | None = None
    read_by: str | None = None
    account: str | None = None

    @classmethod
    def of(cls, row: ApplicationReadingRow) -> ApplicationOut:
        return cls(
            id=row.id,
            platform=row.platform,
            company=row.company,
            title=row.title,
            applied_on=row.applied_on,
            change=row.change,
            job_id=row.job_id,
            candidates=[
                CandidateOut(**c) for c in (row.candidates or row.before.get("candidates", []))
            ],
            undo_until=row.undo_until,
            undone=row.undone_at is not None,
            received_at=row.received_at,
            event=row.event,
            reason=row.reason,
            round_number=row.round_number,
            interview_at=row.interview_at,
            outcome=row.after.get("outcome") if row.change == "outcome_set" else None,
            sender=row.sender,
            subject=row.subject,
            subject_shape=row.subject_shape,
            read_by=row.read_by,
            account=row.account,
        )


class ApplicationList(BaseModel):
    items: list[ApplicationOut]


class Notice(BaseModel):
    changed: int  # jobs email changed that the person has not looked at yet
    waiting: int  # emails that need the person to choose a job


class UndoOut(BaseModel):
    job_id: UUID | None


class Resolve(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID | None = None
    add_as_new: bool = False


class Correct(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: Literal[
        "not_job",
        "applied",
        "under_review",
        "assessment",
        "interview",
        "round_cleared",
        "rejected",
        "offer",
        "closed",
    ]


class CorrectedOut(BaseModel):
    new_reading_id: UUID | None
    change: str | None
    undone: bool


class Resolved(BaseModel):
    job_id: UUID


def _problem(error: Exception) -> ProblemError:
    if isinstance(error, NotACandidateError):
        return ProblemError(
            422, "Choose one of the jobs this email could match.", reason="not_a_candidate"
        )
    if isinstance(error, CannotCreateError):
        return ProblemError(
            422,
            "Only an application or a rejection can be added as a new job.",
            reason="cannot_create",
        )
    if isinstance(error, CannotCorrectError):
        return ProblemError(
            422, "This email has no subject to remember a correction by.", reason="cannot_correct"
        )
    if isinstance(error, ReadingNotFoundError):
        return ProblemError(404, "That application is not on the list.", reason="not_found")
    if isinstance(error, UndoExpiredError):
        return ProblemError(
            409,
            "It is more than 7 days since this was read, so it can no longer be undone.",
            reason="undo_expired",
        )
    if isinstance(error, ReadingChangedSinceError):
        return ProblemError(
            409,
            "The job was changed after this was read, so Undo would lose that change.",
            reason="changed_since",
            field=error.field,
        )
    return ProblemError(409, "This application is already settled.", reason="already_resolved")


def create_applications_router(deps: ApplicationsApiDeps) -> APIRouter:
    router = APIRouter(prefix="/mail/applications", tags=["mail"])

    @router.get("")
    async def list_applications(unseen: bool = Query(default=False)) -> ApplicationList:
        async with deps.sessions() as session:
            rows = await ApplicationReadingsRepo(session).list_recent(unseen_only=unseen)
            return ApplicationList(items=[ApplicationOut.of(r) for r in rows])

    @router.get("/notice")
    async def notice() -> Notice:
        async with deps.sessions() as session:
            repo = ApplicationReadingsRepo(session)
            return Notice(changed=await repo.unseen_changes(), waiting=await repo.waiting())

    @router.post("/seen", status_code=204)
    async def seen() -> Response:
        async with deps.sessions() as session:
            await ApplicationReadingsRepo(session).mark_all_seen(deps.clock.now())
            await session.commit()
        return Response(status_code=204)

    @router.post("/{reading_id}/undo")
    async def undo(reading_id: UUID) -> UndoOut:
        try:
            job_id = await deps.applications.undo(reading_id, deps.clock.now())
        except (ReadingNotFoundError, UndoExpiredError, ReadingChangedSinceError) as error:
            raise _problem(error) from error
        return UndoOut(job_id=job_id)

    @router.post("/{reading_id}/correct")
    async def correct(reading_id: UUID, body: Correct) -> CorrectedOut:
        try:
            done = await deps.applications.correct(reading_id, body.answer, deps.clock.now())
        except (ReadingNotFoundError, ReadingChangedSinceError, CannotCorrectError) as error:
            raise _problem(error) from error
        return CorrectedOut(
            new_reading_id=done.new_reading_id, change=done.change, undone=done.undone
        )

    @router.post("/{reading_id}/resolve")
    async def resolve(reading_id: UUID, body: Resolve) -> Resolved:
        if (body.job_id is None) == (not body.add_as_new):
            raise ProblemError(422, "Choose a job or add it as new.", reason="job_or_add_as_new")
        try:
            job_id = await deps.applications.resolve(reading_id, body.job_id, deps.clock.now())
        except (
            ReadingNotFoundError,
            AlreadyResolvedError,
            NotACandidateError,
            CannotCreateError,
        ) as error:
            raise _problem(error) from error
        return Resolved(job_id=job_id)

    @router.post("/{reading_id}/dismiss", status_code=204)
    async def dismiss(reading_id: UUID) -> Response:
        try:
            await deps.applications.dismiss(reading_id, deps.clock.now())
        except (ReadingNotFoundError, AlreadyResolvedError) as error:
            raise _problem(error) from error
        return Response(status_code=204)

    return router


def create_job_updates_router(deps: ApplicationsApiDeps) -> APIRouter:
    router = APIRouter(prefix="/jobs", tags=["mail"])

    @router.get("/{job_id}/updates")
    async def job_updates(job_id: UUID) -> ApplicationList:
        """What email said about this job: the job's "Updates from email" history."""
        async with deps.sessions() as session:
            rows = await ApplicationReadingsRepo(session).for_job(job_id)
            return ApplicationList(items=[ApplicationOut.of(r) for r in rows])

    return router
