"""The database side of applying an email's update to a job (feature 007, T018).
Nothing here commits."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select

from climb.search.application.updates import RoundInfo
from climb.search.infra.applications_store import SqlApplicationStore
from climb.search.infra.interviews_repo import InterviewsRepo
from climb.search.infra.models import InterviewQuestionRow, InterviewRoundRow
from climb.search.infra.repos import JobsRepo


def _info(row: InterviewRoundRow) -> RoundInfo:
    return RoundInfo(row.id, row.number, row.state, row.kind, row.scheduled_at)


class SqlUpdatesStore(SqlApplicationStore):
    async def rounds_of(self, job_id: UUID) -> list[RoundInfo]:
        rows = await self._session.scalars(
            select(InterviewRoundRow)
            .where(InterviewRoundRow.job_id == job_id)
            .order_by(InterviewRoundRow.number)
            .execution_options(populate_existing=True)
        )
        return [_info(r) for r in rows]

    async def add_round(
        self, job_id: UUID, scheduled_at: datetime | None, from_reading_id: UUID | None
    ) -> RoundInfo:
        row = await InterviewsRepo(self._session).add_round(
            job_id, kind="other", scheduled_at=scheduled_at
        )
        row.from_reading_id = from_reading_id
        await self._session.flush()
        return _info(row)

    async def set_round_state(self, round_id: UUID, state: str) -> None:
        await InterviewsRepo(self._session).update_round(round_id, {"state": state})

    async def set_round_time(self, round_id: UUID, scheduled_at: datetime | None) -> None:
        await InterviewsRepo(self._session).update_round(round_id, {"scheduled_at": scheduled_at})

    async def set_outcome(self, job_id: UUID, outcome: str | None, on: date | None) -> None:
        await JobsRepo(self._session).set_outcome(job_id, outcome, on)

    async def get_round(self, round_id: UUID) -> RoundInfo | None:
        row = await InterviewsRepo(self._session).get_round(round_id)
        return None if row is None else _info(row)

    async def round_has_content(self, round_id: UUID) -> bool:
        row = await InterviewsRepo(self._session).get_round(round_id)
        questions = await self._session.scalar(
            select(func.count())
            .select_from(InterviewQuestionRow)
            .where(InterviewQuestionRow.round_id == round_id)
        )
        return bool(questions) or (row is not None and bool(row.feedback or row.interviewers))

    async def delete_round(self, round_id: UUID) -> None:
        await InterviewsRepo(self._session).delete_round(round_id)

    async def recorded_rank(self, job_id: UUID) -> int:
        return 0  # the readings are the mail module's; mail_wiring's store overrides this
