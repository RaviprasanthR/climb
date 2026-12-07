"""Mikasa records a LinkedIn connection request the person sent (feature 005, contracts/actions.md).

The same use case as "Record a connection request" on the job page. Climb never sends a
request or a message (constitution I); this only notes that the person did. Undo removes the
request with its outreach record (004 undo).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from climb.actions.outreach import RECORD, _current, undo_record
from climb.actions.refs import Ref
from climb.actions.spec import (
    ActionContext,
    ActionError,
    ActionSpec,
    Applied,
    ChangeView,
    ReadResult,
)
from climb.actions.text import bounded
from climb.connections.application.requests import (
    RequestError,
    record_outside_request,
    record_request,
    set_status,
    undo,
)
from climb.connections_wiring import SqlNoticeStore, SqlRequestStore
from climb.drafts.application.sent import NewContact, status_after
from climb.drafts_wiring import SqlSentStore


class ConnectionRequestArgs(BaseModel):
    job: str = Field(description="The job, like job:<id>")
    contact: str | None = Field(None, description="Who it went to, like contact:<id>")
    new_contact_name: str | None = Field(
        None, max_length=120, description="Someone not yet a contact: their name"
    )
    new_contact_role: str | None = Field(None, max_length=120)
    new_contact_linkedin: str | None = Field(None, max_length=500, description="Profile link")
    add_company: bool = Field(
        False, description="Only after the person said yes: add the job's company to the list"
    )
    sent_on: date | None = Field(None, description="The day it was sent, if not today")


def _refusal(error: RequestError) -> ActionError:
    if error.reason == "same_name_contact" and error.ref is not None:
        return ActionError(
            error.reason,
            f"{Ref('contact', error.ref)} has that name at the company. Ask whether it is them.",
        )
    return ActionError(error.reason, str(error))


async def record_connection_request(
    ctx: ActionContext, args: ConnectionRequestArgs
) -> Applied | ActionError:
    job_id = Ref.parse(args.job, expect="job").id
    sent = SqlSentStore(ctx.session)
    before = await sent.job_status(job_id)
    if before is None:
        return ActionError("not_found", "That job is not in Climb.")
    try:
        done = await record_request(
            sent,
            SqlRequestStore(ctx.session),
            job_id,
            contact_id=Ref.parse(args.contact, expect="contact").id if args.contact else None,
            new_contact=NewContact(
                args.new_contact_name, args.new_contact_role, args.new_contact_linkedin
            )
            if args.new_contact_name
            else None,
            add_company=args.add_company,
            sent_on=args.sent_on,
            today=ctx.now.date(),
            now=ctx.now,
            recorded_by="mikasa",
        )
    except RequestError as error:
        return _refusal(error)
    day = args.sent_on or ctx.now.date()
    return Applied(
        "job",
        job_id,
        before,
        status_after(before, "connection_request", None, day),
        f"Recorded your connection request of {day.isoformat()} as Pending.",
        [str(Ref("job", job_id))],
        created_rows=[f"{RECORD}:{done.record_id}"],
    )


class OutsideRequestArgs(BaseModel):
    """A request sent because of a LinkedIn post or a job posting that is not in the list (008)."""

    reason: Literal["post", "posting"]
    source_link: str = Field(max_length=5_000, description="The post's or posting's link")
    recipient_name: str = Field(max_length=500)
    source_title: str | None = Field(None, max_length=500, description="Posting: the job title")
    source_company: str | None = Field(None, max_length=500, description="Posting: the company")
    recipient_role: str | None = Field(None, max_length=500)
    recipient_profile_link: str | None = Field(None, max_length=1_000)
    note: str | None = Field(None, max_length=5_000)
    sent_on: date | None = Field(None, description="If not today")


async def record_outside_connection_request(
    ctx: ActionContext, args: OutsideRequestArgs
) -> Applied | ActionError:
    try:
        done = await record_outside_request(
            SqlRequestStore(ctx.session),
            today=ctx.now.date(),
            now=ctx.now,
            **args.model_dump(),
        )
    except RequestError as error:
        return ActionError(error.reason, str(error))
    return Applied(
        "connection",
        done.id,
        {},
        {"status": "pending"},
        f"Recorded your connection request ({args.reason}) as Pending.",
    )


async def _undo_recording(ctx: ActionContext, change: ChangeView) -> None:
    """Undo of the recording: the request goes away while its 7 days last (008 FR-008)."""
    store = SqlNoticeStore(ctx.session)
    until = await store.recording_undo_until(change.target_id)
    if until is not None and until >= ctx.now:
        await store.remove_request(change.target_id)


class ConnectionStatusArgs(BaseModel):
    connection: str = Field(description="Like connection:<id>")
    status: Literal["accepted", "messaged", "gave_up"]


LABEL = {"accepted": "Accepted", "messaged": "Messaged", "gave_up": "Gave up"}


async def set_connection_status(
    ctx: ActionContext, args: ConnectionStatusArgs
) -> Applied | ActionError:
    request_id = Ref.parse(args.connection, expect="connection").id
    store = SqlNoticeStore(ctx.session)
    before = await store.dates_of(request_id)
    if before is None:
        return ActionError("not_found", "That connection request is not in Climb.")
    try:
        view = await set_status(store, request_id, args.status, ctx.now)
    except RequestError as error:
        return ActionError(error.reason, str(error))
    return Applied(
        "connection",
        request_id,
        {"status": before.status},
        {"status": view.status},
        f"Marked the connection request {LABEL[args.status]}.",
        [] if view.job_id is None else [str(Ref("job", view.job_id))],
    )


async def _status(ctx: ActionContext, request_id: UUID) -> Mapping[str, Any] | None:
    found = await SqlNoticeStore(ctx.session).dates_of(request_id)
    return None if found is None else {"status": found.status}


async def _undo_status(ctx: ActionContext, change: ChangeView) -> None:
    await undo(SqlNoticeStore(ctx.session), change.target_id, ctx.now)


class ListConnectionsArgs(BaseModel):
    status: Literal["pending", "accepted", "messaged", "gave_up"] | None = None
    kind: Literal["job", "post", "posting"] | None = None


async def list_connections(ctx: ActionContext, args: ListConnectionsArgs) -> ReadResult:
    """By ref, reason, status and dates, and the post or posting's own details and the person's
    note, as delimited data (008 FR-013); never the recipient's name, as for contacts (002b
    FR-022): the person says it in the chat."""
    views = await SqlRequestStore(ctx.session).views(args.status, args.kind)
    items = [
        {
            "connection": str(Ref("connection", v.id)),
            "reason": v.reason,
            "status": v.status,
            "sent_on": v.sent_on.isoformat(),
            "accepted_on": v.accepted_on.isoformat() if v.accepted_on else None,
            "messaged_on": v.messaged_on.isoformat() if v.messaged_on else None,
            "closed_on": v.closed_on.isoformat() if v.closed_on else None,
            **({"job": str(Ref("job", v.job_id))} if v.job_id else {}),
            **(
                {
                    "link": bounded(v.source_link, 500).text,
                    "title": bounded(v.source_title or "", 200).text or None,
                    "company": bounded(v.source_company or "", 120).text or None,
                    "note": bounded(v.note or "", 5000).text or None,
                }
                if v.source_link
                else {}
            ),
        }
        for v in views
    ]
    return ReadResult(items=items, total=len(items))


READS: tuple[ActionSpec, ...] = (
    ActionSpec(
        name="list_connections",
        description=(
            "The person's LinkedIn connection requests, newest first: ref, reason (job, post, "
            "posting), status, dates, and a post or posting's link, title, company and the "
            "person's own note. Never the person's name: ask who it was."
        ),
        args=ListConnectionsArgs,
        kind="read",
        handler=list_connections,
        mirrors=("GET /connections",),
    ),
)

CHANGES: tuple[ActionSpec, ...] = (
    ActionSpec(
        name="record_connection_request",
        description=(
            "Record a LinkedIn connection request the person sent for a job (Climb never "
            "sends). It starts as Pending."
        ),
        args=ConnectionRequestArgs,
        kind="small",
        handler=record_connection_request,
        undo=undo_record,
        current=_current,
        invalidate=("jobs", "pipeline", "connections"),
        mirrors=("POST /jobs/{job_id}/connections",),
    ),
    ActionSpec(
        name="record_outside_connection_request",
        description=(
            "Record a LinkedIn connection request the person sent because of a post or a job "
            "posting not in their list (Climb never sends). Starts Pending. Ask only for what is "
            "missing. For a listed job use record_connection_request."
        ),
        args=OutsideRequestArgs,
        kind="small",
        handler=record_outside_connection_request,
        undo=_undo_recording,
        current=_status,
        invalidate=("connections",),
        mirrors=("POST /connections",),
    ),
    ActionSpec(
        name="set_connection_status",
        description=(
            "Mark a recorded LinkedIn connection request Accepted, Messaged or Gave up, as the "
            "person says. Messaged is only for a request not for a listed job."
        ),
        args=ConnectionStatusArgs,
        kind="small",
        handler=set_connection_status,
        undo=_undo_status,
        current=_status,
        invalidate=("jobs", "pipeline", "connections"),
        mirrors=("POST /connections/{request_id}/status",),
    ),
)
