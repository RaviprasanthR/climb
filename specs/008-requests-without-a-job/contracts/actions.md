# Mikasa actions: Connection Requests Without a Listed Job (008)

Staged and confirmed like the 004 and 005 actions; each applied action writes a change record with Undo. Nothing is sent. The recipient's name is something the person says in the chat and Mikasa writes into the request; no read tool returns it (002b FR-022).

## `record_outside_connection_request` (new)

Args (flat): `{reason: "post" | "posting", source_link, recipient_name, source_title?, source_company?, recipient_role?, recipient_profile_link?, note?, sent_on?: date}`.

- Same rules and refusals as `POST /connections` (`missing_field`, `invalid_link`, `too_long`, `date_in_future`, `already_recorded`).
- Mikasa asks only for what is missing, at most two questions (SC-001). For `posting` she needs the title and company; if the person pasted a job link without them, she asks.
- She never records against a listed job with this action; "for the backend job at Acme" is `record_connection_request`.
- Undo: removes the request (its recording window, 7 days).

## `set_connection_status` (changed)

Args: `{connection, status: "accepted" | "messaged" | "gave_up"}`. `messaged` is allowed only for a request without a job that is Accepted; for a listed-job request it is refused with `use_recorded_message`. Undo restores the previous status.

## `list_connections` (new read tool)

Args: `{status?, kind?: "job" | "post" | "posting"}`. Returns for each request: `connection:<id>`, reason, status, dates, and for a post or posting its link, title and company. For a listed-job request, the job ref. **Never the recipient's name** (002b FR-022); the person's name for it is in the chat or on screen. When two requests fit what the person said, Mikasa asks which one.

## `get_job` (unchanged)

Lists only requests for that job.

## Prepared turn from the acceptance notice

For a request without a job, "send your message?" opens Mikasa with a first turn built by the app from the recorded details, for example: "Priya Rao accepted my connection request. I sent it because of her post: <link>. My note: <note>. Write a short LinkedIn message to her." For a posting the turn names the title and company. Mikasa writes the message in the chat; her reply passes the existing check against claims not backed by the confirmed profile. When the person says they sent it, Mikasa calls `set_connection_status` with `messaged`. For a listed-job request the existing draft flow is unchanged.

## Mikasa eval (SC-001)

New cases in `evals/mikasa/cases.py`: record a request for a post (with the link and name); record one for a posting (title and company in the message); record one with the link missing (she asks, does not guess); mark a request's message sent; "I sent Priya a request for the Backend Engineer job at Acme" still goes to `record_connection_request`. The run must keep the existing bars (SC-003 at least 90% right action, 0 risky changes without a card) with the new cases included. A new prompt version is written only if these cases fail.
