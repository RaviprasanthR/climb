"""Start a mail check (contracts/rest-api.md, Checks). The check itself runs in the worker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.mail.application.ports import CheckNotReadyError, CheckRunningError, CheckRuns
from climb.mail.infra.repos import MailChecksRepo
from climb.platform.clock import ClockPort
from climb.platform.web.problems import ProblemError

_ANSWERS = {
    "not_connected": "Connect Gmail first.",
    "needs_reconnect": "Gmail access has ended. Connect again first.",
    "search_running": "A search is already running.",
    "rules_not_approved": "Approve your search rules first.",
}


@dataclass(frozen=True)
class MailChecksApiDeps:
    runs: CheckRuns
    clock: ClockPort
    sessions: async_sessionmaker[AsyncSession]


class StartCheckBody(BaseModel):
    # FR-013e: forget which emails of the last 24 hours were read, so they are read again
    reread_last_day: bool = False
    # 007 FR-022: which mail to read; none is the job-alert check the Explore button always was
    scope: Literal["alerts", "updates"] = "alerts"


class StartedCheckOut(BaseModel):
    search_run_id: UUID


class LatestCheckOut(BaseModel):
    """The result line under a check button (007)."""

    search_run_id: UUID
    scope: str
    started_at: datetime
    ended: str | None
    listed: int
    read: int
    dropped: int
    updates_applied: int
    updates_waiting: int


def create_checks_router(deps: MailChecksApiDeps) -> APIRouter:
    router = APIRouter(prefix="/mail", tags=["mail"])

    @router.post("/checks", status_code=202)
    async def start_check(body: StartCheckBody | None = None) -> StartedCheckOut:
        reread = body is not None and body.reread_last_day
        scope = body.scope if body is not None else "alerts"
        try:
            started = await deps.runs.start(
                trigger="home" if scope == "updates" else "button",
                now=deps.clock.now(),
                reread=reread,
                scope=scope,
            )
        except CheckRunningError as error:
            raise ProblemError(
                409,
                "A check is already running.",
                reason="check_running",
                search_run_id=str(error.search_run_id),
            ) from error
        except CheckNotReadyError as error:
            reason = "rules_not_approved" if error.reason == "no_rules" else error.reason
            raise ProblemError(
                409, _ANSWERS.get(reason, "Cannot check now."), reason=reason
            ) from error
        return StartedCheckOut(search_run_id=started.search_run_id)

    @router.get("/checks/latest")
    async def latest(scope: Literal["alerts", "updates"] = Query()) -> LatestCheckOut | None:
        async with deps.sessions() as session:
            check = await MailChecksRepo(session).latest_of(scope)
            if check is None:
                return None
            return LatestCheckOut(
                search_run_id=check.search_run_id,
                scope=check.scope,
                started_at=check.created_at,
                ended=check.ended,
                listed=check.emails_listed,
                read=check.emails_read,
                dropped=check.dropped,
                updates_applied=check.updates_applied,
                updates_waiting=check.updates_waiting,
            )

    return router
