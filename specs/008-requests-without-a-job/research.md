# Research: Connection Requests Without a Listed Job

Decisions for the open points of the plan. Each reads: decision, reason, alternatives.

## R1. One table with a reason, not a second table or placeholder jobs

- **Decision**: extend `connection_requests` with a `reason` (`job`, `post`, `posting`). A request without a job has no `job_id` and no outreach record.
- **Why**: statuses, the 7-day reminders, Undo, acceptance matching, the Connections list and the Home notices all work on this table. One table means one code path, and the spec's "all three kinds in one list" is a plain query.
- **Alternatives**: a second table `outside_connection_requests` (rejected: every query, notice and matching step would be written twice and merged); a placeholder job per request (rejected by Ravi, 2026-12-06: it would pollute Explore and the pipeline with entries that are not jobs); a bare "person" request with a free-text note (rejected by Ravi: an acceptance would say nothing about why).

## R2. Where the person's details live

- **Decision**: the recipient's name goes in the existing `contact_name` column (already a copy kept when a contact is deleted). New optional columns hold the recipient's role and profile link. The post or posting goes in `source_link`, `source_title` and `source_company`. A free `note` is optional. No contact or company is created.
- **Why**: contacts belong to a company (002b) and the company may not be on the list; a post has no job to hang a company on. Keeping the details on the request needs no new table and no company-adding prompt (005 FR-005 does not apply).
- **Alternatives**: creating a contact under a free-text company (rejected: invents companies and breaks 002b's one-link-per-person-per-company rule); storing everything in one JSON column (rejected: no constraints, no index for the one-open rule).

## R3. The one-open-request rule

- **Decision**: for a request without a job, at most one open (Pending or Accepted) request exists per recipient and source link. Two stored keys make it a unique index: `recipient_key` (the existing `name_key` of the name) and `source_key` (the existing `link_key` of the post or posting link). The 005 index on (job, contact) stays for listed jobs.
- **Why**: the same helpers already define "same person" and "same link" for contacts (002b), so the rule is the same everywhere. A different post by the same person is a different request, as the spec allows.
- **Alternatives**: unique on name only (rejected: blocks a second, genuinely different post); no rule and a warning only (rejected: FR-005 says refuse).

## R4. Matching an acceptance email

- **Decision**: the matcher is unchanged. The pending-candidates query now returns, for each request, the contact's profile link or, when there is no contact, the request's own `recipient_profile_link`; the name is `contact_name` as today. When a unique name match saves a profile link, it is saved on the contact if there is one, else on the request.
- **Why**: 005's rules (slug first, exact name only when the request has no link, two or more matches ask) are the behaviour the spec asks to keep (FR-010, SC-003, SC-009). Only the data source of the link changes.
- **Alternatives**: a separate matching pass for requests without a job (rejected: a person can have both kinds, and an acceptance matching one of each must ask; one pass does that).

## R5. Undo of a recording without a job

- **Decision**: a request without a job has no outreach record, so it keeps its own `recording_undo_until` (7 days). Undo within it deletes the request. A status change keeps its own undo through `previous` and `undo_until`, as in 005. The Undo endpoint removes the request when there is no status change to undo, and answers "no content"; otherwise it restores the previous status as today.
- **Why**: FR-008 asks for an Undo of every recording and status change. A separate window keeps the recording Undo available after a status change was undone.
- **Alternatives**: always create an outreach record (rejected: that table and its undo are job-bound, and the record would need a job).

## R6. The message, and the Messaged status, without a draft

- **Decision**: no new draft kind and no job-less draft. The "send your message?" notice opens Mikasa with a prepared turn built from the recorded details (the person's name, the reason, the post or posting title and company, the note). Mikasa writes the message in the chat; her reply goes through the existing check that rejects claims not backed by the confirmed profile. The person marks it sent with a status action: a button on the request, or "I sent it" to Mikasa. `set_connection_status` accepts `messaged`, and refuses it for a listed-job request (that one is moved by the recorded LinkedIn message, as in 005 FR-008).
- **Why**: stored drafts, their prompts and their keyword extraction are job-bound (004). Building a job-less draft path would be a feature of its own. A chat message is shown to the person and never sent, which is all constitution I asks.
- **Alternatives**: a job-less `referral_message` draft (rejected: touches the drafts module, prompts and tables for little gain); an outreach record without a job (rejected: same reason as R5).

## R7. Mikasa's tools and the eval

- **Decision**: one new action `record_outside_connection_request` (flat arguments: reason, link, recipient name, optional role, company, title, note, profile link, date); `set_connection_status` gains `messaged`; one new read tool `list_connections` returns, for each request, its ref, reason, status, dates and the post or posting's title, company and link, but never the recipient's name (002b FR-022). Mikasa finds a request by kind, date and posting, and asks the person when two fit. The `mikasa` eval gains cases for recording a post, recording a posting, and marking a message sent. A new prompt version is written only if those cases fail.
- **Why**: a separate action keeps each tool's schema small for the model; the read tool is needed because `get_job` only lists a job's requests. The name stays out of the model's reads, as for contacts.
- **Alternatives**: making `job` optional on `record_connection_request` (rejected: a model can then forget the job by mistake and silently record a request without one).

## R8. Views, API and notices

- **Decision**: `ConnectionView` and `ConnectionOut` gain the reason and the source fields, and `job` becomes optional. The list query uses outer joins to the job, the contact and the outreach record (a request without a job, or one attached later, has none), and `outreach_record_id` becomes optional in the view. The deleted-job filter becomes "no job, or a job not deleted". `GET /connections` gains a `kind` filter. The frontend builds the "for" text in one helper from these fields, used by the list, the notices and the prepared message turn.
- **Why**: one place decides what a request "was for", so the notice, the list and the chat agree (SC-004).
- **Alternatives**: a computed `for_label` string from the server (rejected: the list needs the link and the text separately, and the text is presentation).

## R9. Attaching to a job later

- **Decision**: attach sets the reason to `job` and the `job_id`, moves the source fields into `previous.attached` (so Undo can put them back), marks the job inquired when it is not in the pipeline (005 FR-004), and refuses with "already recorded" when the job already has an open request to the same person. The request keeps no outreach record: for a listed-job request that is allowed (the column is optional), and its job page entry and notices work from the request row.
- **Why**: it keeps the history of the request and needs no new table. Undo reuses the 7-day `undo_until`.
- **Alternatives**: creating a new listed-job request and deleting the old (rejected: loses the sent date, status and acceptance link).

## R10. Migration and rollback

- **Decision**: `0037` adds the columns with the reason defaulting to `job`, drops the NOT NULL on `job_id` and `outreach_record_id`, swaps the check constraints, and adds the partial unique index and a kind index. The downgrade first deletes the requests that are not for a listed job (they could not exist before), then restores the NOT NULLs and constraints, as `0034` does.
- **Why**: every existing row is a listed-job request, so no data is rewritten. FR-018 holds by construction.
- **Alternatives**: a backfill with explicit values (rejected: the default does it).
