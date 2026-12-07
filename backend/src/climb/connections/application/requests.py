"""Recording a LinkedIn connection request the person sent for a job (005 FR-001..FR-006).

Climb never sends anything (constitution I). The recording itself is 004's outreach record
(``record_outreach``, channel ``connection_request``), so the job's status and Undo work as they do
for every other outreach; the wiring adds the Pending request with that record.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol
from uuid import UUID

from climb.connections.application.acceptances import (
    UNDO_WINDOW,
    StatusStore,
    UndoError,
    change_to,
    undo_status,
)
from climb.connections.domain.reasons import OutsideRequest, ReasonError, check_outside, name_key
from climb.connections.domain.status import NotAllowed
from climb.connections.domain.status import keep_waiting as next_reminder
from climb.drafts.application.sent import (
    NewContact,
    SentError,
    SentStore,
    record_outreach,
    status_after,
)


@dataclass(frozen=True, slots=True)
class RecordedRequest:
    id: UUID
    record_id: UUID
    job_state: str
    undo_until: datetime


@dataclass(frozen=True, slots=True)
class RecordedOutside:
    id: UUID
    undo_until: datetime


@dataclass(frozen=True, slots=True)
class ContactView:
    id: UUID
    name: str
    role: str | None
    linkedin_url: str | None


@dataclass(frozen=True, slots=True)
class ConnectionView:
    """A request as the job page and the Connections tab show it (FR-018, FR-019)."""

    id: UUID
    job_id: UUID | None  # None for a request for a post or a posting (008)
    job_title: str | None
    company: str | None
    contact: ContactView | None  # None once the contact was deleted, or with no job; name is kept
    contact_name: str
    sent_on: date
    status: str
    accepted_on: date | None
    messaged_on: date | None
    closed_on: date | None
    undo_until: datetime | None
    outreach_record_id: UUID | None
    reason: str = "job"  # job | post | posting
    source_link: str | None = None
    source_title: str | None = None
    source_company: str | None = None
    recipient_role: str | None = None
    recipient_profile_link: str | None = None
    note: str | None = None

    @property
    def last_change_on(self) -> date:
        return max(
            d for d in (self.sent_on, self.accepted_on, self.messaged_on, self.closed_on) if d
        )


class RequestError(Exception):
    def __init__(
        self, reason: str, message: str, ref: UUID | None = None, field: str | None = None
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.ref = ref  # the request already recorded, or the same-name contact to offer
        self.field = field  # the field a refusal is about (008)


class RequestStore(Protocol):
    async def open_request(self, job_id: UUID, contact_id: UUID) -> UUID | None: ...

    async def same_name_contact(self, job_id: UUID, name: str) -> UUID | None: ...

    async def for_record(self, record_id: UUID) -> UUID | None: ...

    async def open_outside(self, recipient_key: str, source_key: str) -> UUID | None:
        """The open request for that person and link, when there is one (008 FR-005)."""
        ...

    async def add_outside(self, request: OutsideRequest, *, undo_until: datetime) -> UUID: ...

    async def views_for_job(self, job_id: UUID) -> list[ConnectionView] | None:
        """None when there is no such job."""
        ...

    async def views(self, status: str | None, kind: str | None = None) -> list[ConnectionView]:
        """Every request across jobs, newest first (FR-018); ``kind`` is its reason (008)."""
        ...


async def record_request(
    sent: SentStore,
    store: RequestStore,
    job_id: UUID,
    *,
    contact_id: UUID | None,
    new_contact: NewContact | None,
    add_company: bool,
    sent_on: date | None,
    today: date,
    now: datetime,
    recorded_by: str,
) -> RecordedRequest:
    if (contact_id is None) == (new_contact is None):
        raise RequestError("contact_or_new_contact", "Pick a contact or name a new one.")
    if sent_on is not None and sent_on > today:
        raise RequestError("date_in_future", "The date cannot be in the future.")
    if new_contact is not None:
        same = await store.same_name_contact(job_id, new_contact.name)
        if same is not None:
            raise RequestError(
                "same_name_contact", "A contact with that name is already listed.", same
            )
    if contact_id is not None:
        existing = await store.open_request(job_id, contact_id)
        if existing is not None:
            raise RequestError(
                "already_recorded", "A request to this person for this job is open.", existing
            )
    try:
        done = await record_outreach(
            sent,
            job_id,
            channel="connection_request",
            purpose=None,
            contact_id=contact_id,
            sent_on=sent_on,
            today=today,
            now=now,
            recorded_by=recorded_by,
            new_contact=new_contact,
            add_company=add_company,
        )
    except SentError as error:
        raise RequestError(error.reason, str(error)) from error
    request_id = await store.for_record(done.record_id)
    if request_id is None:  # the wiring adds it with the record; nothing else can be open
        raise RequestError("already_recorded", "A request to this person for this job is open.")
    return RecordedRequest(request_id, done.record_id, done.job_state, done.undo_until)


async def record_outside_request(
    store: RequestStore,
    *,
    reason: str,
    recipient_name: str | None,
    source_link: str | None,
    today: date,
    now: datetime,
    source_title: str | None = None,
    source_company: str | None = None,
    recipient_role: str | None = None,
    recipient_profile_link: str | None = None,
    note: str | None = None,
    sent_on: date | None = None,
) -> RecordedOutside:
    """A request for a LinkedIn post or a job posting outside the list (008 FR-001..FR-006).
    Nothing is created but the request: no job, company or contact (FR-003)."""
    try:
        request = check_outside(
            reason=reason,
            recipient_name=recipient_name,
            source_link=source_link,
            today=today,
            source_title=source_title,
            source_company=source_company,
            recipient_role=recipient_role,
            recipient_profile_link=recipient_profile_link,
            note=note,
            sent_on=sent_on,
        )
    except ReasonError as error:
        raise RequestError(error.reason, str(error), field=error.field) from error
    existing = await store.open_outside(request.recipient_key, request.source_key)
    if existing is not None:
        raise RequestError("already_recorded", "That request is already recorded.", existing)
    until = now + UNDO_WINDOW
    return RecordedOutside(await store.add_outside(request, undo_until=until), until)


class ChangeStore(StatusStore, Protocol):
    async def set_remind_on(self, request_id: UUID, on: date) -> None: ...

    async def recording_undo_until(self, request_id: UUID) -> datetime | None:
        """When the Undo of a request's recording ends; None when it has none (a listed job's
        recording is undone as its outreach record)."""
        ...

    async def remove_request(self, request_id: UUID) -> None: ...

    async def view(self, request_id: UUID) -> ConnectionView | None: ...


async def _view(store: ChangeStore, request_id: UUID) -> ConnectionView:
    view = await store.view(request_id)
    if view is None:
        raise RequestError("not_found", "That connection request does not exist.")
    return view


async def set_status(
    store: ChangeStore, request_id: UUID, to: str, now: datetime
) -> ConnectionView:
    """Accepted or Gave up by hand, today (FR-009). A hand-marked Accepted is like an email one:
    it asks for the message the same way."""
    view = await _view(store, request_id)
    if to == "messaged" and view.reason == "job":
        raise RequestError(
            "use_recorded_message", "Record the LinkedIn message; the request moves with it."
        )
    try:
        await change_to(store, request_id, to, now.date(), now)
    except NotAllowed as error:
        raise RequestError("not_allowed", str(error)) from error
    return await _view(store, request_id)


async def keep_waiting(store: ChangeStore, request_id: UUID, today: date) -> ConnectionView:
    """Hide the waiting notice for another 7 days (FR-015)."""
    current = await store.dates_of(request_id)
    if current is None:
        raise RequestError("not_found", "That connection request does not exist.")
    if current.status != "pending":
        raise RequestError("not_allowed", "Only a Pending request can keep waiting.")
    await store.set_remind_on(request_id, next_reminder(today))
    return await _view(store, request_id)


async def undo(store: ChangeStore, request_id: UUID, now: datetime) -> ConnectionView | None:
    """Undo the request's last status change (FR-006). Messaged for a listed job came from a
    recorded message, so it is undone with that message; that recording is undone as its outreach
    record (004). A request without a job has none: with no status change left to undo, Undo
    removes the request within its own 7 days and answers ``None`` (008 FR-008)."""
    view = await store.view(request_id)
    if view is None:
        raise RequestError("not_found", "That connection request does not exist.")
    if view.reason == "job" and view.status == "messaged":
        raise RequestError(
            "nothing_to_undo", "Undo the message on the job page; the request goes back with it."
        )
    try:
        await undo_status(store, request_id, now)
    except UndoError as error:
        if error.reason != "nothing_to_undo" or view.reason == "job":
            raise RequestError(error.reason, str(error)) from error
        until = await store.recording_undo_until(request_id)
        if until is None:
            raise RequestError(error.reason, str(error)) from error
        if until < now:
            raise RequestError("undo_expired", "The 7 days to undo this have passed.") from error
        await store.remove_request(request_id)
        return None
    return await _view(store, request_id)


class AttachStore(ChangeStore, Protocol):
    async def open_for_person(self, job_id: UUID, person_key: str) -> UUID | None:
        """The job's open request to someone with that ``name_key``, when there is one."""
        ...

    async def apply_attach(
        self,
        request_id: UUID,
        job_id: UUID,
        *,
        job_before: dict[str, Any],
        job_after: dict[str, Any],
        undo_until: datetime,
    ) -> None: ...


async def attach_to_job(
    store: AttachStore, sent: SentStore, request_id: UUID, job_id: UUID, now: datetime
) -> ConnectionView:
    """A request for a post or a posting becomes a request for a listed job (008 FR-017). The job
    is marked inquired as for any recorded request (005 FR-004); Undo puts both back for 7 days."""
    view = await _view(store, request_id)
    if view.reason == "job":
        raise RequestError("not_outside", "That request is already for a job.")
    before = await sent.job_status(job_id)
    if before is None:
        raise RequestError("not_found", "That job does not exist.")
    open_one = await store.open_for_person(job_id, name_key(view.contact_name))
    if open_one is not None:
        raise RequestError(
            "already_recorded", "A request to this person for this job is open.", open_one
        )
    after = status_after(before, "connection_request", None, now.date())
    if after != before:
        await sent.set_job_status(job_id, after["state"], now.date(), "connection_request")
    await store.apply_attach(
        request_id, job_id, job_before=before, job_after=after, undo_until=now + UNDO_WINDOW
    )
    return await _view(store, request_id)
