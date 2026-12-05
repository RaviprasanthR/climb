"""Repositories for the mail tables. Method names avoid ``post``, ``put`` and ``delete`` as call
names where the no-send scanner bans them in scanned packages; deletes use ``remove``/``clear``."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from climb.mail.application.ports import MailRole
from climb.mail.domain.senders import SeedSender, normalize_address
from climb.mail.infra.models import (
    ApplicationReadingRow,
    MailCheckRow,
    MailConnectionRow,
    MailCorrectionRow,
    MailReadMessageRow,
    MailSenderRow,
)

PURPOSE = "job_alert"


class SenderExistsError(ValueError):
    """That address is already on the list."""


class BuiltInSenderError(ValueError):
    """A built-in sender can be switched off, not removed."""


class ConnectionRepo:
    """The mailbox links, one per role (005 R6). No row means not connected; for the LinkedIn role
    it means "same as the job-search account"."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, role: MailRole = "job_search") -> MailConnectionRow | None:
        return await self._session.scalar(
            select(MailConnectionRow).where(MailConnectionRow.role == role)
        )

    async def get_for_share(self, role: MailRole | None = None) -> MailConnectionRow | None:
        """A link (the role's, or any), locked until the transaction ends: a Disconnect or Delete
        all removing it waits for a batch being stored, and a batch after it finds no link."""
        query = select(MailConnectionRow).limit(1).with_for_update(read=True)
        if role is not None:
            query = query.where(MailConnectionRow.role == role)
        return await self._session.scalar(query)

    async def connect(
        self, address: str, now: datetime, role: MailRole = "job_search"
    ) -> MailConnectionRow:
        """Create the link, or update it (a reconnect): connected, the error cleared."""
        values: dict[str, Any] = {
            "address": address,
            "state": "connected",
            "connected_at": now,
            "last_error": None,
        }
        # One statement, so a double click cannot hit the unique (provider, role) twice.
        await self._session.execute(
            pg_insert(MailConnectionRow)
            .values(provider="gmail", role=role, **values)
            .on_conflict_do_update(
                index_elements=[MailConnectionRow.provider, MailConnectionRow.role], set_=values
            )
        )
        row = await self.get(role)
        assert row is not None
        await self._session.refresh(row)
        return row

    async def set_state(
        self, state: str, error: str | None = None, role: MailRole = "job_search"
    ) -> None:
        await self._session.execute(
            update(MailConnectionRow)
            .where(MailConnectionRow.role == role)
            .values(state=state, last_error=error)
        )

    async def mark_check_started(self, now: datetime) -> None:
        await self._session.execute(update(MailConnectionRow).values(last_check_started_at=now))

    async def remove(self, role: MailRole | None = None) -> None:
        """One account's link, or every link (Delete all my data)."""
        statement = delete(MailConnectionRow)
        if role is not None:
            statement = statement.where(MailConnectionRow.role == role)
        await self._session.execute(statement)


class SendersRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[MailSenderRow]:
        rows = await self._session.scalars(
            select(MailSenderRow).order_by(
                MailSenderRow.built_in.desc(), MailSenderRow.site, MailSenderRow.address
            )
        )
        return list(rows)

    async def merge_seed(self, seed: Sequence[SeedSender]) -> int:
        """Add the shipped addresses that are missing; an existing row, and its switch, is kept."""
        if not seed:
            return 0
        # DO NOTHING on a clash: the API and the worker may both start at once.
        result = await self._session.execute(
            pg_insert(MailSenderRow)
            .values(
                [
                    {
                        "address": s.address,
                        "site": s.site,
                        "purpose": s.purpose,
                        "built_in": True,
                        "enabled": True,
                    }
                    for s in seed
                ]
            )
            .on_conflict_do_nothing(index_elements=[MailSenderRow.address])
            .returning(MailSenderRow.id)
        )
        return len(result.all())

    async def enabled_addresses(self, purpose: str = PURPOSE) -> list[str]:
        rows = await self._session.scalars(
            select(MailSenderRow.address)
            .where(MailSenderRow.enabled.is_(True), MailSenderRow.purpose == purpose)
            .order_by(MailSenderRow.address)
        )
        return list(rows)

    async def add_custom(self, address: str, purpose: str = PURPOSE) -> MailSenderRow:
        clean = normalize_address(address)
        # One statement: a double click is a clash answered here, never a 500.
        row = await self._session.scalar(
            pg_insert(MailSenderRow)
            .values(address=clean, site="other", purpose=purpose, built_in=False, enabled=True)
            .on_conflict_do_nothing(index_elements=[MailSenderRow.address])
            .returning(MailSenderRow)
        )
        if row is None:
            raise SenderExistsError(f"{clean} is already on the list.")
        return cast(MailSenderRow, row)

    async def get(self, sender_id: UUID) -> MailSenderRow | None:
        return await self._session.get(MailSenderRow, sender_id)

    async def set_enabled(self, sender_id: UUID, enabled: bool) -> None:
        await self._session.execute(
            update(MailSenderRow).where(MailSenderRow.id == sender_id).values(enabled=enabled)
        )

    async def remove(self, sender_id: UUID) -> None:
        row = await self.get(sender_id)
        if row is None:
            return
        if row.built_in:
            raise BuiltInSenderError("A built-in sender can be switched off, not removed.")
        await self._session.execute(delete(MailSenderRow).where(MailSenderRow.id == sender_id))


class ReadMessagesRepo:
    """Which emails were read, so none is read twice (FR-011). Never the email itself."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def already_read(self, message_ids: Sequence[str]) -> set[str]:
        """The ids that are final. One waiting for the AI (``needs_ai``) is read again."""
        if not message_ids:
            return set()
        rows = await self._session.scalars(
            select(MailReadMessageRow.provider_message_id).where(
                MailReadMessageRow.provider_message_id.in_(message_ids),
                MailReadMessageRow.outcome != "needs_ai",
            )
        )
        return set(rows)

    async def forget_since(self, when: datetime) -> None:
        """Forget the emails received since ``when`` (FR-013e). Their sightings keep their jobs;
        the link to the email record goes empty, as on Disconnect."""
        await self._session.execute(
            delete(MailReadMessageRow).where(MailReadMessageRow.received_at >= when)
        )

    async def record(
        self,
        message_id: str,
        sender: str,
        received_at: datetime,
        outcome: str,
        reader: str | None,
        jobs_found: int,
        injection_signals: list[Any],
        mail_check_id: UUID | None,
        read_at: datetime,
        purpose: str = PURPOSE,
    ) -> UUID:
        """Note that a message was read; a message seen before (waiting for the AI) is updated.
        Returns the record's id (the one that stays when a final answer was already there)."""
        values: dict[str, Any] = {
            "sender": sender,
            "received_at": received_at,
            "purpose": purpose,
            "outcome": outcome,
            "reader": reader,
            "jobs_found": jobs_found,
            "injection_signals": injection_signals,
            "mail_check_id": mail_check_id,
            "read_at": read_at,
        }
        statement = pg_insert(MailReadMessageRow).values(provider_message_id=message_id, **values)
        # Only a message still waiting for the AI is overwritten: a slower check that also saw it
        # as ``needs_ai`` must not undo a final answer.
        row_id = await self._session.scalar(
            statement.on_conflict_do_update(
                index_elements=[MailReadMessageRow.provider_message_id],
                set_=values,
                where=MailReadMessageRow.outcome == "needs_ai",
            ).returning(MailReadMessageRow.id)
        )
        if row_id is None:  # a final answer was already there: keep it, say which record it is
            row_id = await self._session.scalar(
                select(MailReadMessageRow.id).where(
                    MailReadMessageRow.provider_message_id == message_id
                )
            )
        assert row_id is not None
        return cast(UUID, row_id)

    async def count(self) -> int:
        return int(await self._session.scalar(select(func.count(MailReadMessageRow.id))) or 0)

    async def clear(self) -> None:
        await self._session.execute(delete(MailReadMessageRow))


class MailChecksRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, search_run_id: UUID, trigger: str, window_start: datetime, scope: str = "all"
    ) -> MailCheckRow:
        row = MailCheckRow(
            search_run_id=search_run_id, trigger=trigger, window_start=window_start, scope=scope
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def latest(self) -> MailCheckRow | None:
        return await self._session.scalar(
            select(MailCheckRow).order_by(MailCheckRow.created_at.desc()).limit(1)
        )

    async def latest_of(self, scope: str) -> MailCheckRow | None:
        """The latest check that read this kind of mail: its own scope, or a scheduled ``all``."""
        return await self._session.scalar(
            select(MailCheckRow)
            .where(MailCheckRow.scope.in_((scope, "all")))
            .order_by(MailCheckRow.created_at.desc())
            .limit(1)
        )

    async def get_for_run(self, search_run_id: UUID) -> MailCheckRow | None:
        return await self._session.scalar(
            select(MailCheckRow).where(MailCheckRow.search_run_id == search_run_id)
        )

    async def get(self, check_id: UUID) -> MailCheckRow | None:
        return await self._session.get(MailCheckRow, check_id)

    async def mark_failed(self, check_id: UUID) -> None:
        """End a check the runner gave up on (its totals so far stay as they were)."""
        await self._session.execute(
            update(MailCheckRow).where(MailCheckRow.id == check_id).values(ended="failed")
        )

    async def set_counts(
        self,
        check_id: UUID,
        *,
        listed: int,
        skipped: int,
        read: int,
        unreadable: int,
        more_remaining: bool,
        acceptances: int = 0,
        dropped: int = 0,
    ) -> None:
        """The running totals, written after every batch so the page can show progress."""
        await self._session.execute(
            update(MailCheckRow)
            .where(MailCheckRow.id == check_id)
            .values(
                emails_listed=listed,
                emails_skipped=skipped,
                emails_read=read,
                emails_unreadable=unreadable,
                more_remaining=more_remaining,
                acceptances=acceptances,
                dropped=dropped,
            )
        )

    async def finish(
        self,
        check_id: UUID,
        *,
        listed: int,
        skipped: int,
        read: int,
        unreadable: int,
        more_remaining: bool,
        ended: str,
        acceptances: int = 0,
        dropped: int = 0,
        updates_applied: int = 0,
        updates_waiting: int = 0,
        accounts: list[dict[str, Any]] | None = None,
    ) -> None:
        await self._session.execute(
            update(MailCheckRow)
            .where(MailCheckRow.id == check_id)
            .values(
                emails_listed=listed,
                emails_skipped=skipped,
                emails_read=read,
                emails_unreadable=unreadable,
                more_remaining=more_remaining,
                acceptances=acceptances,
                dropped=dropped,
                updates_applied=updates_applied,
                updates_waiting=updates_waiting,
                ended=ended,
                **({} if accounts is None else {"accounts": accounts}),
            )
        )

    async def clear(self) -> None:
        await self._session.execute(delete(MailCheckRow))


class ApplicationReadingsRepo:
    """Application confirmations that were read (004). Nothing here commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_recent(
        self, *, unseen_only: bool, limit: int = 100
    ) -> list[ApplicationReadingRow]:
        """Confirmations and updates read from email, and the emails waiting for the person."""
        query = select(ApplicationReadingRow).where(
            or_(
                ApplicationReadingRow.kind.in_(("confirmation", "update")),
                ApplicationReadingRow.change == "waiting",
            )
        )
        if unseen_only:
            query = query.where(ApplicationReadingRow.seen_at.is_(None))
        rows = await self._session.scalars(
            query.order_by(ApplicationReadingRow.created_at.desc()).limit(limit)
        )
        return list(rows)

    async def for_job(self, job_id: UUID, *, limit: int = 100) -> list[ApplicationReadingRow]:
        """What email said about one job, newest first (the job's "Updates from email")."""
        rows = await self._session.scalars(
            select(ApplicationReadingRow)
            .where(ApplicationReadingRow.job_id == job_id)
            .order_by(ApplicationReadingRow.received_at.desc(), ApplicationReadingRow.id.desc())
            .limit(limit)
        )
        return list(rows)

    async def unseen_changes(self) -> int:
        """Changes the person has not looked at yet: a job created, moved, given a round or an
        outcome, or a step recorded on it."""
        count = await self._session.scalar(
            select(func.count())
            .select_from(ApplicationReadingRow)
            .where(
                ApplicationReadingRow.seen_at.is_(None),
                ApplicationReadingRow.change.in_(
                    ("created", "moved", "round_added", "round_updated", "outcome_set", "recorded")
                ),
                ApplicationReadingRow.undone_at.is_(None),
            )
        )
        return int(count or 0)

    async def waiting(self) -> int:
        """Emails that need the person: no job, two jobs, not sure (until linked or dismissed)."""
        count = await self._session.scalar(
            select(func.count())
            .select_from(ApplicationReadingRow)
            .where(
                ApplicationReadingRow.change.in_(("waiting", "left_for_person")),
                ApplicationReadingRow.undone_at.is_(None),
            )
        )
        return int(count or 0)

    async def counts_for_check(self, mail_check_id: UUID) -> tuple[int, int]:
        """Jobs one check's emails changed, and its emails still waiting (007 FR-020)."""
        changed = ("created", "moved", "round_added", "round_updated", "outcome_set")
        rows = await self._session.execute(
            select(ApplicationReadingRow.change, func.count())
            .where(
                ApplicationReadingRow.mail_check_id == mail_check_id,
                ApplicationReadingRow.change.in_((*changed, "waiting", "left_for_person")),
            )
            .group_by(ApplicationReadingRow.change)
        )
        by_change = dict(rows.tuples().all())
        applied = sum(by_change.get(c, 0) for c in changed)
        return applied, by_change.get("waiting", 0) + by_change.get("left_for_person", 0)

    async def mark_all_seen(self, now: datetime) -> None:
        await self._session.execute(
            update(ApplicationReadingRow)
            .where(ApplicationReadingRow.seen_at.is_(None))
            .values(seen_at=now)
        )


class MailCorrectionsRepo:
    """Corrections the person made, remembered by sender and subject shape (007 R10). Nothing
    here commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def answers(self) -> dict[tuple[str, str], str]:
        """Every correction, by ``(sender, subject_shape)``, for one check."""
        rows = await self._session.execute(
            select(
                MailCorrectionRow.sender, MailCorrectionRow.subject_shape, MailCorrectionRow.answer
            )
        )
        return {(sender, shape): answer for sender, shape, answer in rows}

    async def list_all(self) -> list[MailCorrectionRow]:
        rows = await self._session.scalars(
            select(MailCorrectionRow).order_by(MailCorrectionRow.created_at.desc())
        )
        return list(rows)

    async def save(
        self, sender: str, subject_shape: str, answer: str, from_reading_id: UUID | None
    ) -> MailCorrectionRow:
        """A new correction for the same sender and shape replaces the old one."""
        existing = await self._session.scalar(
            select(MailCorrectionRow).where(
                MailCorrectionRow.sender == sender,
                MailCorrectionRow.subject_shape == subject_shape,
            )
        )
        if existing is None:
            existing = MailCorrectionRow(sender=sender, subject_shape=subject_shape, answer=answer)
            self._session.add(existing)
        existing.answer = answer
        existing.from_reading_id = from_reading_id
        await self._session.flush()
        return existing

    async def remove(self, correction_id: UUID) -> bool:
        gone = await self._session.scalar(
            delete(MailCorrectionRow)
            .where(MailCorrectionRow.id == correction_id)
            .returning(MailCorrectionRow.id)
        )
        return gone is not None
