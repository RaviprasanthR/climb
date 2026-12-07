"""Composition root for mail (feature 002c): where ``climb.mail`` meets the rest of the app."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from climb.connections_wiring import SqlAcceptanceSink
from climb.mail.application.connection import ConnectionService, Publish
from climb.mail.application.consents import PendingConsents
from climb.mail.application.ports import (
    AcceptanceSink,
    AlreadyResolvedError,
    CannotCorrectError,
    CannotCreateError,
    CheckAbandonedError,
    CheckNotReadyError,
    CheckRunningError,
    Corrected,
    GoogleAuth,
    MailboxProfile,
    MailReader,
    NotACandidateError,
    ReadEmail,
    ReadingChangedSinceError,
    ReadingNotFoundError,
    SinkCounts,
    StartedCheck,
    UndoExpiredError,
)
from climb.mail.domain.confirmations.readers import VIA_OF_PLATFORM
from climb.mail.domain.links import clean_link
from climb.mail.domain.senders import window_start
from climb.mail.domain.updates.shape import subject_shape
from climb.mail.domain.updates.subject import thread_subject
from climb.mail.infra.fake_gmail import FakeGmail
from climb.mail.infra.fake_google import FakeGoogle
from climb.mail.infra.gmail_client import GmailClient, GmailProfile
from climb.mail.infra.google_oauth import GoogleOAuth
from climb.mail.infra.models import ApplicationReadingRow, MailReadMessageRow
from climb.mail.infra.repos import (
    ConnectionRepo,
    MailChecksRepo,
    MailCorrectionsRepo,
    ReadMessagesRepo,
    SendersRepo,
)
from climb.mail.infra.secrets_file import SecretsFile
from climb.mail.infra.seed import load_seed
from climb.mail.infra.store import SqlMailStore
from climb.mail.workflow.ai_read import MailAiDeps
from climb.mail.workflow.check import CheckDeps
from climb.mail.workflow.schedule import ScheduleDeps, after_company_search
from climb.platform.clock import ClockPort
from climb.platform.config.settings import Settings
from climb.platform.runtime.domain.run_state import RunStatus
from climb.platform.runtime.infra.runs_repo import Run, RunsRepo
from climb.platform.runtime.runner import Notify
from climb.search.api.runs import MailPipelineOut, MailRunOut, MailUnreadableOut
from climb.search.application.alerts import AlertPosting, store_alert_postings
from climb.search.application.applications import (
    ApplicationInput,
    ApplicationOutcome,
    ChangedSinceError,
    KnownJob,
    record_application,
    resolve_application,
    undo_application,
)
from climb.search.application.search import SearchAlreadyRunningError, StartedSearch
from climb.search.application.updates import (
    RANK,
    JobUpdate,
    UpdateChangedSinceError,
    UpdateOutcome,
    apply_update,
    resolve_update,
    undo_update,
)
from climb.search.application.updates import (
    CannotCreateError as CannotCreateUpdateError,
)
from climb.search.domain.rules_serialization import rules_from_dict
from climb.search.domain.tech_names import TechTable
from climb.search.infra.applications_store import SqlApplicationStore
from climb.search.infra.models import AlertSightingRow, JobRow, RelevanceDecisionRow
from climb.search.infra.repos import RuleSetsRepo, SearchRunsRepo
from climb.search.infra.search_store import WORKFLOW as SEARCH_WORKFLOW
from climb.search.infra.search_store import AlertSearchStore
from climb.search.infra.updates_store import SqlUpdatesStore

_log = logging.getLogger(__name__)


async def seed_mail_senders(sessions: async_sessionmaker[AsyncSession], path: Path) -> int:
    """Load the shipped sender list at start-up; no file means nothing to load. Returns how many
    addresses were new. A bad file stops start-up, like the other shipped tables."""
    if not await asyncio.to_thread(path.exists):
        return 0
    seed = await asyncio.to_thread(load_seed, path)
    async with sessions() as session:
        added = await SendersRepo(session).merge_seed(seed)
        await session.commit()
        return added


def _secrets_file(settings: Settings) -> SecretsFile:
    return SecretsFile(settings.data_dir / "secrets" / "gmail.json", os.environ)


def build_reader(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    publish: Publish,
) -> MailReader:
    """The mailbox a check reads: scripted synthetic mail for the e2e stack, else real Gmail.
    When Gmail refuses the saved access the connection is marked "reconnect" (FR-005)."""
    if settings.mail == "fake":
        if settings.fake_gmail_dir is None:
            raise ValueError("CLIMB_MAIL=fake needs CLIMB_FAKE_GMAIL_DIR.")
        return FakeGmail(settings.fake_gmail_dir)
    store = SqlMailStore(sessions)

    async def access_ended(message: str) -> None:
        await store.set_state("needs_reconnect", message[:300])
        try:
            await publish("mail.connection_changed", {"state": "needs_reconnect"})
        except Exception:  # an event only refreshes the page
            return

    return GmailClient(
        auth=GoogleOAuth(), secrets=_secrets_file(settings), on_access_ended=access_ended
    )


def build_check_deps(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    clock: ClockPort,
    publish: Publish,
    synonyms: Mapping[str, tuple[str, ...]],
    tech_names: TechTable,
    enqueue: Callable[[UUID], Awaitable[None]],
    ai: MailAiDeps | None = None,
) -> CheckDeps:
    """Everything the worker's mail check needs."""
    return CheckDeps(
        sessions=sessions,
        reader=build_reader(settings, sessions, publish),
        sink=SqlAlertSink(sessions, synonyms, tech_names, SqlAcceptanceSink()),
        runs=SqlCheckRuns(sessions, enqueue),
        clock=clock,
        publish=publish,
        ai=ai,
    )


def chain_mail_after_search(
    notify: Notify,
    sessions: async_sessionmaker[AsyncSession],
    schedule: ScheduleDeps,
) -> Notify:
    """Wrap the runner's notice: when a company search has finished (not stopped, not failed),
    Gmail is read too (FR-021, "Search now"). The mail check starts only after the search run is
    marked done, because only one search may be active at a time."""

    async def wrapped(run: Run) -> None:
        await notify(run)
        if run.workflow != SEARCH_WORKFLOW or run.state.status is not RunStatus.done:
            return
        try:
            async with sessions() as session:
                search_run = await SearchRunsRepo(session).by_workflow_run(run.id)
            if search_run is None or search_run.outcome != "finished":
                return
            await after_company_search(schedule)
        except Exception:
            # the search itself is done and its result stands; reading mail is a bonus
            _log.warning("Could not start the mail check after a search.", exc_info=True)

    return wrapped


def make_stop_check(
    sessions: async_sessionmaker[AsyncSession], *, wait_seconds: float = 30.0
) -> Callable[[], Awaitable[None]]:
    """Disconnect first asks a running mail check to stop and waits for it to end (FR-004)."""

    async def stop_running_check() -> None:
        async with sessions() as session:
            repo = SearchRunsRepo(session)
            runs = [r for r in (await repo.active(), await repo.active_updates()) if r]
            ids = [r.id for r in runs if r.mode in ("mail_alerts", "mail_updates")]
            for run_id in ids:
                await repo.request_stop(run_id)
            await session.commit()
        for _ in range(int(wait_seconds / 0.25)):
            async with sessions() as session:
                open_runs = [await SearchRunsRepo(session).get(i) for i in ids]
            if all(r is None or r.outcome is not None for r in open_runs):
                return
            await asyncio.sleep(0.25)

    return stop_running_check


def build_connection_service(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    clock: ClockPort,
    publish: Publish,
    stop_check: Callable[[], Awaitable[None]] | None = None,
) -> ConnectionService:
    """The connection use cases over real Google, or the scripted one (``CLIMB_MAIL=fake``)."""
    auth: GoogleAuth
    profile: MailboxProfile
    if settings.mail == "fake":
        if settings.fake_gmail_dir is None:
            raise ValueError("CLIMB_MAIL=fake needs CLIMB_FAKE_GMAIL_DIR.")
        fake = FakeGoogle(settings.fake_gmail_dir)
        auth, profile = fake, fake
    else:
        auth, profile = GoogleOAuth(), GmailProfile()
    return ConnectionService(
        store=SqlMailStore(sessions),
        secrets=_secrets_file(settings),
        auth=auth,
        profile=profile,
        consents=PendingConsents(clock),
        clock=clock,
        redirect_uri=f"http://localhost:{settings.port}/api/v1/mail/google/callback",
        stop_check=stop_check or make_stop_check(sessions),
        publish=publish,
    )


class SqlAlertSink:
    """Records a batch of read emails and stores their jobs through the search module, in one
    transaction (``AlertBatchSink``). This is the one place the mail and search tables meet."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        synonyms: Mapping[str, tuple[str, ...]],
        tech_names: TechTable,
        acceptances: AcceptanceSink | None = None,
    ) -> None:
        self._sessions = sessions
        self._synonyms = synonyms
        self._tech_names = tech_names
        self._acceptances = acceptances

    async def store(
        self,
        *,
        search_run_id: UUID,
        mail_check_id: UUID,
        batch_no: int,
        emails: Sequence[ReadEmail],
        now: datetime,
    ) -> SinkCounts:
        async with self._sessions() as session:
            run = await SearchRunsRepo(session).get(search_run_id)
            if run is None or await ConnectionRepo(session).get_for_share() is None:
                # Delete all my data or Disconnect happened while this check was running: nothing
                # may be written back (the read-email records, the jobs) after the person said no
                raise CheckAbandonedError
            # an updates check (007) has no rule set and adds nothing to Explore
            rule_set = await RuleSetsRepo(session).get(run.rule_set_id) if run.rule_set_id else None
            if rule_set is None and run.mode != "mail_updates":
                raise CheckAbandonedError
            reads = ReadMessagesRepo(session)
            postings: list[AlertPosting] = []
            changed = 0
            taken = 0
            for email in emails:
                changed += await _record_application_email(session, email, mail_check_id, now)
                message_id = await reads.record(
                    email.message_id,
                    email.sender,
                    email.received_at,
                    email.outcome,
                    email.reader,
                    len(email.jobs),
                    email.injection_signals,
                    mail_check_id,
                    now,
                    purpose="connection_update"
                    if email.connection
                    else "application_update"
                    if email.confirmation or email.application_kind or email.update
                    else "job_alert",
                )
                taken += await self._take_acceptance(session, email, mail_check_id, now)
                postings.extend(
                    AlertPosting(
                        title=job.title,
                        company=job.company,
                        location=job.location,
                        link=job.link,
                        clean_link=clean_link(job.site, job.link),
                        posting_id=job.posting_id,
                        site=job.site,
                        alert_date=job.alert_date,
                        posted_at=job.posted_at,
                        injection_signals=email.injection_signals,
                        read_message_id=message_id,
                        read_by=job.read_by,
                    )
                    for job in email.jobs
                )
            counts = await store_alert_postings(
                AlertSearchStore(session),  # commits the read records and the jobs together
                search_run_id=search_run_id,
                batch_no=batch_no,
                postings=postings,
                rules=rules_from_dict(rule_set.rules if rule_set else {}),
                synonyms=self._synonyms,
                tech_names=self._tech_names,
                now=now,
            )
        return SinkCounts(
            new=counts.new,
            already_known=counts.already_known,
            left_out=counts.left_out,
            already_in_pipeline=counts.already_in_pipeline,
            possible_duplicates=counts.possible_duplicates,
            in_pipeline_titles=counts.in_pipeline_titles,
            applications_changed=changed,
            acceptances=taken,
        )

    async def _take_acceptance(
        self, session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
    ) -> int:
        """One acceptance in its own savepoint: a failure skips that email, never the batch."""
        if email.acceptance is None or self._acceptances is None:
            return 0
        try:
            async with session.begin_nested():
                outcome = await self._acceptances.take(
                    session,
                    message_id=email.message_id,
                    mail_check_id=mail_check_id,
                    received_at=email.received_at,
                    acceptance=email.acceptance,
                    now=now,
                )
        except IntegrityError as error:
            _log.warning("acceptance skipped: %s", type(error.orig).__name__)
            return 0
        return 0 if outcome == "unchanged" else 1


async def _record_application_email(
    session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
) -> int:
    """One email's application reading in its own savepoint: a row the tables refuse (a key a
    staged job holds, a reading another check stored first) skips that email, never the batch."""
    if email.confirmation is None and email.application_kind != "unsure" and email.update is None:
        return 0
    try:
        async with session.begin_nested():
            if email.confirmation is not None:
                return await record_confirmation(session, email, mail_check_id, now)
            if email.update is not None:
                return await record_update(session, email, mail_check_id, now)
            await record_unsure(session, email, mail_check_id, now)
            return 0
    except IntegrityError as error:
        _log.warning("application email skipped: %s", type(error.orig).__name__)
        return 0


UNDO_DAYS = 7  # a change a mail check made can be undone for a week (004 FR-016)


class MailUpdatesStore(SqlUpdatesStore):
    """The updates store with the step earlier emails recorded, which lives in the mail tables."""

    async def recorded_rank(self, job_id: UUID) -> int:
        events = await self._session.scalars(
            select(ApplicationReadingRow.event).where(
                ApplicationReadingRow.job_id == job_id,
                ApplicationReadingRow.kind == "update",
                ApplicationReadingRow.undone_at.is_(None),
                ApplicationReadingRow.event.is_not(None),
            )
        )
        return max((RANK[e] for e in events if e in RANK), default=0)


async def _already_applied(session: AsyncSession, email: ReadEmail) -> bool:
    """The same email read before, by its Gmail id or by its key (FR-014)."""
    same = ApplicationReadingRow.provider_message_id == email.message_id
    if email.message_key:
        same = or_(same, ApplicationReadingRow.message_key == email.message_key)
    return await session.scalar(select(ApplicationReadingRow.id).where(same).limit(1)) is not None


type _Record[R] = Callable[[AsyncSession, ReadEmail, UUID, datetime], Awaitable[R]]


def _race_safe[R](skipped: R) -> Callable[[_Record[R]], _Record[R]]:
    """Two checks can read one email at once; the loser's insert hits the unique id or key.
    Its savepoint rolls back (job change included) and the email counts as already read."""

    def decorate(fn: _Record[R]) -> _Record[R]:
        @wraps(fn)
        async def guarded(
            session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
        ) -> R:
            try:
                async with session.begin_nested():
                    return await fn(session, email, mail_check_id, now)
            except IntegrityError:
                if await _already_applied(session, email):
                    return skipped
                raise

        return guarded

    return decorate


@_race_safe(0)
async def record_confirmation(
    session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
) -> int:
    """Turn one read confirmation into an applied job and its reading (004 T011). Returns 1 when
    a job was created or moved to applied. A confirmation read before changes nothing."""
    job = email.confirmation
    assert job is not None
    if await _already_applied(session, email):
        return 0
    data = ApplicationInput(
        company=job.company,
        title=job.title,
        place=job.place,
        applied_on=job.applied_on,
        applied_via=job.applied_via,
        link=job.link,
        ats_vendor=job.platform if job.platform_job_id else None,
        requisition_id=job.platform_job_id,
        pay_text=job.pay_text,
    )
    outcome = await record_application(SqlApplicationStore(session), data, now)
    before = outcome.before or (
        {"candidates": [{"id": str(i), "title": t} for i, t in outcome.candidates]}
        if outcome.candidates
        else {}
    )
    session.add(
        ApplicationReadingRow(
            mail_check_id=mail_check_id,
            provider_message_id=email.message_id,
            message_key=email.message_key,
            sender=email.sender,
            received_at=email.received_at,
            platform=job.platform,
            read_by=job.read_by,
            kind="confirmation",
            company=job.company,
            title=job.title,
            place=job.place,
            applied_on=job.applied_on,
            job_id=outcome.job_id,
            change=outcome.change,
            before=before,
            undo_until=now + timedelta(days=UNDO_DAYS),
        )
    )
    await session.flush()
    return 1 if outcome.change in ("created", "moved") else 0


@_race_safe(None)
async def record_unsure(
    session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
) -> None:
    """An email that may be an application: listed for the person, no job marked (FR-008)."""
    if await _already_applied(session, email):
        return
    session.add(
        ApplicationReadingRow(
            mail_check_id=mail_check_id,
            provider_message_id=email.message_id,
            message_key=email.message_key,
            sender=email.sender,
            received_at=email.received_at,
            platform=email.sender.rsplit("@", 1)[-1][:40] or "other",
            read_by="ai",
            kind="unsure",
            change="none",
            undo_until=now,
        )
    )
    await session.flush()


def _settle(row: ApplicationReadingRow, outcome: UpdateOutcome) -> None:
    """Keep what the tracker did (or why it waits) on the reading, for Undo and for the list."""
    row.change = outcome.change
    row.reason = outcome.reason
    row.job_id = outcome.job_id
    row.before = outcome.before
    row.after = outcome.after
    row.candidates = [{"id": str(i), "title": t} for i, t in outcome.candidates]
    if outcome.change == "left_for_person":  # the same shape 004's "this is the job" reads
        row.before = {"candidates": row.candidates}


async def _thread_job(
    session: AsyncSession, email: ReadEmail, store: MailUpdatesStore
) -> tuple[KnownJob | None, int | None]:
    """The job the latest earlier email of the same thread was put on (not undone), and the round
    number that email gave: same sender, same subject once reply, forward and reminder marks are
    off."""
    if not email.subject:
        return None, None
    wanted = thread_subject(email.subject)
    earlier = await session.execute(
        select(
            ApplicationReadingRow.subject,
            ApplicationReadingRow.job_id,
            ApplicationReadingRow.round_number,
        )
        .where(
            func.lower(ApplicationReadingRow.sender) == email.sender.lower(),
            ApplicationReadingRow.job_id.is_not(None),
            ApplicationReadingRow.undone_at.is_(None),
            ApplicationReadingRow.subject.is_not(None),
        )
        .order_by(ApplicationReadingRow.received_at.desc())
    )
    for subject, job_id, round_number in earlier:
        if subject and job_id and thread_subject(subject) == wanted:
            return await store.get(job_id), round_number
    return None, None


@_race_safe(0)
async def record_update(
    session: AsyncSession, email: ReadEmail, mail_check_id: UUID, now: datetime
) -> int:
    """An application email read by its wording (007): its reading is stored, and an update the
    tracker can place changes its job at once, with ``before`` and ``after`` for Undo. One that is
    not sure, or that matches no job or two, waits for the person with its reason. Returns 1 when
    a job changed."""
    update = email.update
    assert update is not None
    if await _already_applied(session, email):
        return 0
    row = ApplicationReadingRow(
        mail_check_id=mail_check_id,
        provider_message_id=email.message_id,
        message_key=email.message_key,
        sender=email.sender,
        received_at=email.received_at,
        platform=email.site or "other",
        read_by=update.read_by,
        kind="update" if update.kind == "update" else "unsure",
        event=update.event,
        company=update.company,
        title=update.role,
        round_number=update.round_number,
        interview_at=update.interview_at,
        subject=email.subject or None,
        subject_shape=update.subject_shape,
        change="waiting",
        reason=email.reason or "not_sure",
        undo_until=now + timedelta(days=UNDO_DAYS),
    )
    session.add(row)
    await session.flush()  # the reading's id marks the rounds it adds
    if update.kind != "update" or update.event is None:
        return 0
    store = MailUpdatesStore(session)
    thread_job, thread_round = await _thread_job(session, email, store)
    outcome = await apply_update(
        store,
        JobUpdate(
            event=update.event,
            company=update.company,
            role=update.role,
            sent_on=email.received_at.date(),
            # a reminder repeats the round its thread already gave: the same round, not a new one
            round_number=None if update.round_number == thread_round else update.round_number,
            interview_at=update.interview_at,
            applied_via=VIA_OF_PLATFORM.get(email.site or "", "other_site"),
        ),
        now,
        reading_id=row.id,
        thread_job=thread_job,
    )
    _settle(row, outcome)
    if update.event == "applied":  # 004's Undo of an applied job reads these two
        row.applied_on = email.received_at.date()
    await session.flush()
    return 1 if outcome.change in ("created", "moved", "round_added", "outcome_set") else 0


def _application_input(row: ApplicationReadingRow) -> ApplicationInput:
    return ApplicationInput(
        company=row.company or "",
        title=row.title,
        place=row.place,
        applied_on=row.applied_on or row.received_at.date(),
        applied_via=VIA_OF_PLATFORM.get(row.platform, "other_site"),
    )


class SqlApplications:
    """``ApplicationsPort``: Undo and resolve, with the job side in the search module (004)."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def undo(self, reading_id: UUID, now: datetime) -> UUID | None:
        async with self._sessions() as session:
            row = await session.get(ApplicationReadingRow, reading_id, with_for_update=True)
            if row is None:
                raise ReadingNotFoundError(str(reading_id))
            if row.undone_at is not None:
                return None if row.change == "created" else row.job_id
            if now > row.undo_until:
                raise UndoExpiredError(str(reading_id))
            try:
                if row.kind == "update" and row.event not in (None, "applied"):  # 007
                    if row.job_id is not None and row.change in (
                        "created",
                        "round_added",
                        "round_updated",
                        "outcome_set",
                    ):
                        await undo_update(
                            SqlUpdatesStore(session),
                            row.change,
                            row.job_id,
                            dict(row.before),
                            dict(row.after),
                        )
                else:
                    outcome = ApplicationOutcome(row.change, row.job_id, dict(row.before))  # type: ignore[arg-type]
                    await undo_application(
                        SqlApplicationStore(session), outcome, _application_input(row)
                    )
            except UpdateChangedSinceError as error:
                raise ReadingChangedSinceError(str(reading_id), error.field) from error
            except ChangedSinceError as error:
                raise ReadingChangedSinceError(str(reading_id)) from error
            row.undone_at = now
            job_id = None if row.change == "created" else row.job_id  # a created job is gone
            await session.commit()
            return job_id

    async def resolve(self, reading_id: UUID, job_id: UUID | None, now: datetime) -> UUID:
        async with self._sessions() as session:
            row = await session.get(ApplicationReadingRow, reading_id, with_for_update=True)
            if row is None:
                raise ReadingNotFoundError(str(reading_id))
            if row.kind == "update" and row.change == "waiting":  # 007
                return await self._resolve_update(session, row, job_id, now)
            if row.change != "left_for_person":
                raise AlreadyResolvedError(str(reading_id))
            offered = {c["id"] for c in (row.before or {}).get("candidates", [])}
            if job_id is not None and str(job_id) not in offered:
                raise NotACandidateError(str(job_id))
            store = SqlApplicationStore(session)
            try:
                outcome = await resolve_application(store, _application_input(row), job_id, now)
            except LookupError as error:
                raise ReadingNotFoundError(str(job_id)) from error
            assert outcome.job_id is not None
            row.change, row.job_id, row.before = outcome.change, outcome.job_id, outcome.before
            row.undo_until = now + timedelta(days=UNDO_DAYS)
            await session.commit()
            return outcome.job_id

    async def _resolve_update(
        self, session: AsyncSession, row: ApplicationReadingRow, job_id: UUID | None, now: datetime
    ) -> UUID:
        """The person's choice for an update that waited (FR-015): the job it is about, or a new
        one. Two jobs and a closed job offer their candidates; any other reason takes any job."""
        if row.event is None:
            raise CannotCreateError(str(row.id))  # nothing to apply: it can only be dismissed
        offered = {c["id"] for c in row.candidates or []}
        if (
            job_id is not None
            and row.reason in ("two_jobs", "closed_job")
            and str(job_id) not in offered
        ):
            raise NotACandidateError(str(job_id))
        update = JobUpdate(
            event=row.event,  # type: ignore[arg-type]
            company=row.company,
            role=row.title,
            sent_on=row.received_at.date(),
            round_number=row.round_number,
            interview_at=row.interview_at,
            applied_via=VIA_OF_PLATFORM.get(row.platform, "other_site"),
        )
        try:
            outcome = await resolve_update(MailUpdatesStore(session), update, job_id, now, row.id)
        except CannotCreateUpdateError as error:
            raise CannotCreateError(str(row.id)) from error
        except LookupError as error:
            raise ReadingNotFoundError(str(job_id)) from error
        assert outcome.job_id is not None
        _settle(row, outcome)
        row.undo_until = now + timedelta(days=UNDO_DAYS)
        await session.commit()
        return outcome.job_id

    async def dismiss(self, reading_id: UUID, now: datetime) -> None:
        async with self._sessions() as session:
            row = await session.get(ApplicationReadingRow, reading_id, with_for_update=True)
            if row is None:
                raise ReadingNotFoundError(str(reading_id))
            if row.change not in ("waiting", "left_for_person"):
                raise AlreadyResolvedError(str(reading_id))
            row.change = "dismissed"
            await session.commit()

    async def correct(self, reading_id: UUID, answer: str, now: datetime) -> Corrected:
        async with self._sessions() as session:
            row = await session.get(ApplicationReadingRow, reading_id)
            if row is None:
                raise ReadingNotFoundError(str(reading_id))
            shape = row.subject_shape or subject_shape(row.subject or "", row.company, row.title)
            if not shape:
                raise CannotCorrectError(str(reading_id))
            change, sender = row.change, row.sender
            was_undone, in_time = row.undone_at is not None, now <= row.undo_until
        waits = change in ("waiting", "left_for_person")
        undone = False
        if not waits and not was_undone and in_time:
            await self.undo(reading_id, now)  # refuses with changed_since: nothing is saved
            undone = True
        async with self._sessions() as session:
            row = await session.get_one(ApplicationReadingRow, reading_id, with_for_update=True)
            await MailCorrectionsRepo(session).save(sender, shape, answer, reading_id)
            if waits:
                row.change = "dismissed"
            new_id, new_change = None, None
            if answer != "not_job" and (waits or undone or was_undone) and in_time:
                new = await _apply_correction(session, row, answer, now)
                new_id, new_change = new.id, new.change
            await session.commit()
        return Corrected(new_id, new_change, undone)


async def _apply_correction(
    session: AsyncSession, old: ApplicationReadingRow, answer: str, now: datetime
) -> ApplicationReadingRow:
    """The corrected event as a reading of its own, applied to its job like any other email."""
    timed = answer in ("interview", "round_cleared")
    new = ApplicationReadingRow(
        mail_check_id=old.mail_check_id,
        provider_message_id=f"corrected-{old.id}"[:64],
        sender=old.sender,
        received_at=old.received_at,
        platform=old.platform,
        read_by="correction",
        kind="update",
        event=answer,
        company=old.company,
        title=old.title,
        round_number=old.round_number if timed else None,
        interview_at=old.interview_at if timed else None,
        subject=old.subject,
        subject_shape=old.subject_shape,
        change="waiting",
        reason="not_sure",
        undo_until=now + timedelta(days=UNDO_DAYS),
    )
    session.add(new)
    await session.flush()
    outcome = await apply_update(
        MailUpdatesStore(session),
        JobUpdate(
            event=answer,  # type: ignore[arg-type]
            company=new.company,
            role=new.title,
            sent_on=new.received_at.date(),
            round_number=new.round_number,
            interview_at=new.interview_at,
            applied_via=VIA_OF_PLATFORM.get(new.platform, "other_site"),
        ),
        now,
        reading_id=new.id,
    )
    _settle(new, outcome)
    await session.flush()
    return new


CHECK_NOT_QUEUED = "The mail check could not be started. Please try again."


class SqlCheckRuns:
    """A mail check as a search run: creates it, finds it again, and ends it (``CheckRuns``)."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        enqueue: Callable[[UUID], Awaitable[None]],
    ) -> None:
        self._sessions = sessions
        self._enqueue = enqueue

    async def start(
        self, *, trigger: str, now: datetime, reread: bool = False, scope: str = "all"
    ) -> StartedCheck:
        async with self._sessions() as session:
            connection = await ConnectionRepo(session).get()
            if connection is None:
                raise CheckNotReadyError("not_connected")
            if connection.state != "connected":
                raise CheckNotReadyError("needs_reconnect")
            if scope == "updates":
                started = await self._create_updates_run(session, now)
            else:
                started = await self._create_alerts_run(session, now)
            window = window_start(now)
            if reread:
                # only once this check holds the one-at-a-time lock (the run above): a check that is
                # already reading never sees its records vanish. The forgotten emails' sightings go
                # too: reading them again adds each one anew, never as a second alert.
                forgotten = select(MailReadMessageRow.id).where(
                    MailReadMessageRow.received_at >= window
                )
                await session.execute(
                    delete(AlertSightingRow).where(AlertSightingRow.read_message_id.in_(forgotten))
                )
                await ReadMessagesRepo(session).forget_since(window)
            check = await MailChecksRepo(session).create(
                started.search_run_id, trigger, window, scope
            )
            await session.commit()
        try:
            await self._enqueue(started.run_id)
        except BaseException:
            # nothing will ever run it: end it now, or it would block every later search and check
            await self._abandon(started.run_id, started.search_run_id, check.id, now)
            raise
        return StartedCheck(started.search_run_id, check.id, window, scope)

    async def _create_alerts_run(self, session: AsyncSession, now: datetime) -> StartedSearch:
        approved = await RuleSetsRepo(session).approved()
        if approved is None:
            raise CheckNotReadyError("no_rules")
        store = AlertSearchStore(session)
        active = await SearchRunsRepo(session).active()
        if active is not None:
            if active.mode == "mail_alerts":  # a second press: show the check that runs
                raise CheckRunningError(active.id)
            raise CheckNotReadyError("search_running")
        try:
            return await store.create_run(approved.id, "mail_alerts", now)
        except SearchAlreadyRunningError as error:
            raise CheckNotReadyError("search_running") from error

    async def _create_updates_run(self, session: AsyncSession, now: datetime) -> StartedSearch:
        """No rules and no search lock: it adds nothing to Explore, so it runs beside a search
        (007 FR-022). Only another updates check blocks it."""
        runs = SearchRunsRepo(session)
        if (active := await runs.active_updates()) is not None:
            raise CheckRunningError(active.id)
        try:
            async with session.begin_nested():  # the database allows one active updates check
                workflow = await RunsRepo(session).create("mail_updates")
        except IntegrityError as error:
            active = await runs.active_updates()
            if active is None:
                raise
            raise CheckRunningError(active.id) from error
        run = await runs.create(
            workflow_run_id=workflow.id,
            rule_set_id=None,
            mode="mail_updates",
            company_order=[],
            started_at=now,
        )
        return StartedSearch(run.id, workflow.id)

    async def _abandon(
        self, run_id: UUID, search_run_id: UUID, check_id: UUID, now: datetime
    ) -> None:
        async with self._sessions() as session:
            await RunsRepo(session).transition(run_id, RunStatus.failed)
            await MailChecksRepo(session).mark_failed(check_id)
            await SearchRunsRepo(session).finish(
                search_run_id, outcome="failed", finished_at=now, stop_message=CHECK_NOT_QUEUED
            )
            await session.commit()

    async def locate(self, workflow_run_id: UUID) -> StartedCheck | None:
        async with self._sessions() as session:
            run = await SearchRunsRepo(session).by_workflow_run(workflow_run_id)
            if run is None:
                return None
            check = await MailChecksRepo(session).get_for_run(run.id)
            if check is None:
                return None
            return StartedCheck(run.id, check.id, check.window_start, check.scope)

    async def stop_requested(self, search_run_id: UUID) -> bool:
        async with self._sessions() as session:
            run = await SearchRunsRepo(session).get(search_run_id)
            return bool(run and run.stop_requested)

    async def finish(
        self, search_run_id: UUID, *, outcome: str, message: str | None, now: datetime
    ) -> None:
        async with self._sessions() as session:
            await SearchRunsRepo(session).finish(
                search_run_id, outcome=outcome, finished_at=now, stop_message=message
            )
            await session.commit()


async def mail_run_details(session: AsyncSession, search_run_id: UUID) -> MailRunOut | None:
    """The mail numbers of a check, for ``GET /search/runs*`` (search never imports mail)."""
    check = await MailChecksRepo(session).get_for_run(search_run_id)
    if check is None:
        return None
    rows = await session.execute(
        select(
            MailReadMessageRow.sender,
            MailReadMessageRow.received_at,
            MailReadMessageRow.outcome,
        )
        .where(
            MailReadMessageRow.mail_check_id == check.id,
            or_(
                MailReadMessageRow.outcome.in_(("unreadable", "needs_ai")),
                # an email with no jobs in it that no one expected jobs from is not a problem
                and_(MailReadMessageRow.outcome == "no_jobs", MailReadMessageRow.reader.is_(None)),
            ),
        )
        .order_by(MailReadMessageRow.received_at.desc())
        .limit(50)
    )
    # jobs this check left out because the person already has them in the pipeline, and jobs in
    # the pipeline that an email of this check showed again (same link); deleted jobs never count
    left_out = (
        select(JobRow.id)
        .join(RelevanceDecisionRow, RelevanceDecisionRow.job_id == JobRow.id)
        .where(
            RelevanceDecisionRow.search_run_id == search_run_id,
            RelevanceDecisionRow.rule_key == "already_in_pipeline",
        )
    )
    sighted = (
        select(AlertSightingRow.job_id)
        .join(MailReadMessageRow, MailReadMessageRow.id == AlertSightingRow.read_message_id)
        .where(MailReadMessageRow.mail_check_id == check.id)
    )
    pipeline = await session.execute(
        select(JobRow.id, JobRow.title, JobRow.company_name)
        .where(
            JobRow.state != "deleted",
            or_(
                JobRow.id.in_(left_out),
                and_(JobRow.state.in_(("applied", "inquired")), JobRow.id.in_(sighted)),
            ),
        )
        .order_by(JobRow.title, JobRow.id)
        .limit(200)
    )
    return MailRunOut(
        trigger=check.trigger,
        window_start=check.window_start,
        emails_listed=check.emails_listed,
        emails_skipped=check.emails_skipped,
        emails_read=check.emails_read,
        emails_unreadable=check.emails_unreadable,
        more_remaining=check.more_remaining,
        ended=check.ended,
        unreadable=[
            MailUnreadableOut(sender=r.sender, received_at=r.received_at, why=r.outcome)
            for r in rows
        ],
        already_in_pipeline=[
            MailPipelineOut(job_id=r.id, title=r.title, company=r.company_name) for r in pipeline
        ],
        scope=check.scope,
        dropped=check.dropped,
        updates_applied=check.updates_applied,
        updates_waiting=check.updates_waiting,
    )
