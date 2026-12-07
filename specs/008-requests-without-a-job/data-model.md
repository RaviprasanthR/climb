# Data Model: Connection Requests Without a Listed Job

One table changes: `connection_requests` (005, migration `0031`), by migration `0037_requests_without_a_job`. No new table. `connection_acceptances` and `outreach_records` are unchanged.

## `connection_requests` (changed)

| Column | Change | Notes |
|---|---|---|
| `reason` | NEW, text, NOT NULL, default `job` | one of `job`, `post`, `posting` |
| `job_id` | now NULLABLE | set only for reason `job`; cascade on job delete as before |
| `outreach_record_id` | now NULLABLE | set for requests recorded on a job; the unique constraint stays (several NULLs are allowed) |
| `contact_name` | unchanged | the recipient's name; for a request without a job it is the only place the name lives (at most 200 characters) |
| `recipient_role` | NEW, text, NULL | at most 120 characters |
| `recipient_profile_link` | NEW, text, NULL | a LinkedIn profile link; matched like a contact's link |
| `source_link` | NEW, text, NULL | the post or posting link; at most 2000 characters |
| `source_title` | NEW, text, NULL | the posting's job title; at most 200 characters |
| `source_company` | NEW, text, NULL | the posting's company (or, for a post, the poster's company); at most 120 characters |
| `note` | NEW, text, NULL | the person's own note; at most 5000 characters (500 in 0037; 0038 raised it so a whole pasted post fits) |
| `recipient_key` | NEW, text, NULL | `name_key(contact_name)`; set for reasons `post` and `posting` |
| `source_key` | NEW, text, NULL | `link_key(source_link)`; set for reasons `post` and `posting` |
| `recording_undo_until` | NEW, timestamptz, NULL | the 7-day Undo of the recording itself, for a request without a job |
| `previous` | unchanged | the last status change; an attach also keeps `{"attached": {...}}` here so Undo can put the source fields back |

`acceptance_id`, `status`, `accepted_on`, `messaged_on`, `closed_on`, `remind_on`, `message_asked_at`, `stale_asked_at`, `undo_until` and `sent_on` are unchanged.

### Constraints

- `reason_values`: `reason IN ('job', 'post', 'posting')`.
- `job_iff_listed`: `(reason = 'job') = (job_id IS NOT NULL)`.
- `outside_has_link`: `reason = 'job' OR (source_link IS NOT NULL AND recipient_key IS NOT NULL AND source_key IS NOT NULL)`.
- `posting_has_title_company`: `reason <> 'posting' OR (source_title IS NOT NULL AND source_company IS NOT NULL)`.
- `listed_has_no_source`: `reason <> 'job' OR (source_link IS NULL AND source_title IS NULL AND source_company IS NULL AND recipient_key IS NULL AND source_key IS NULL)`.
- Length checks on each new text column (limits above).
- The existing `status_values`, `status_dates` and `previous_object` checks stay.

### Indexes

- Kept: `ix_connection_requests_job_id`; `uq_connection_requests_open` on (`job_id`, `contact_id`) where the status is Pending or Accepted (rows without a job have a NULL `job_id` and fall outside it).
- NEW `uq_connection_requests_open_outside` on (`recipient_key`, `source_key`) where `reason <> 'job'` and the status is Pending or Accepted (FR-005).
- NEW `ix_connection_requests_reason` on (`reason`) for the kind filter.

## State transitions

Unchanged (005 FR-007): Pending to Accepted or Gave up; Accepted to Messaged or Gave up; Messaged and Gave up are final except by Undo. The one addition: **Messaged** for a request without a job is reached by the status action (button or Mikasa), because there is no recorded LinkedIn message to cause it. The same action is refused for a listed-job request.

Attach (reason `post` or `posting` to `job`) is a separate change with its own Undo, not a status change.

## Reads (views)

`ConnectionView` gains `reason`, `source_link`, `source_title`, `source_company`, `recipient_role`, `recipient_profile_link` and `note`; `job_id`, `job_title` and `company` become optional. The list query joins the job and the contact with outer joins, and hides a request only when its job is deleted. The Undo time shown is `undo_until`, else `recording_undo_until`, else the outreach record's.

## Validation rules (the pure `reasons.py`)

- A link must be a web link (`http` or `https`) with a host, at most 2000 characters; it is never opened. The normalised key is the existing `link_key`.
- Names, titles, companies, roles and notes are trimmed, control characters removed, length-limited; empty strings count as missing.
- `post` needs link and name; `posting` needs link, title, company and name; the date is not in the future (FR-006).

## Migration `0037`

- Upgrade: add the columns (reason defaults to `job`), drop the two NOT NULLs, add the constraints and indexes. No row is rewritten.
- Downgrade: delete the rows whose reason is not `job` (they cannot exist in the old shape), drop the new indexes and constraints and columns, restore the NOT NULLs.
- Tests: an up test (old rows become `job`, constraints reject a half-filled row) and a down test (outside rows removed, listed rows kept), as for `0034`.

## Unchanged data

Contacts (002b), outreach records and drafts (004), acceptance readings (005), jobs. A request without a job touches none of them.
