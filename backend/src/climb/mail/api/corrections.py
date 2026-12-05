"""Remembered corrections (007 R10, contracts/rest-api.md): listed and removed in Settings. They
are made with ``POST /mail/applications/{id}/correct``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.mail.infra.repos import MailCorrectionsRepo
from climb.platform.web.problems import ProblemError


@dataclass(frozen=True)
class CorrectionsApiDeps:
    sessions: async_sessionmaker[AsyncSession]


class CorrectionOut(BaseModel):
    id: UUID
    sender: str
    subject_shape: str
    answer: str
    created_at: datetime


def create_corrections_router(deps: CorrectionsApiDeps) -> APIRouter:
    router = APIRouter(prefix="/mail/corrections", tags=["mail"])

    @router.get("")
    async def list_corrections() -> list[CorrectionOut]:
        async with deps.sessions() as session:
            rows = await MailCorrectionsRepo(session).list_all()
            return [
                CorrectionOut(
                    id=r.id,
                    sender=r.sender,
                    subject_shape=r.subject_shape,
                    answer=r.answer,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    @router.delete("/{correction_id}", status_code=204)
    async def remove_correction(correction_id: UUID) -> Response:
        async with deps.sessions() as session:
            if not await MailCorrectionsRepo(session).remove(correction_id):
                raise ProblemError(404, "That correction is not on the list.", reason="not_found")
            await session.commit()
        return Response(status_code=204)

    return router
