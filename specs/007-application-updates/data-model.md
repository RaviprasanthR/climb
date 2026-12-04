# Data Model: Application updates from email (007)

Migration `0034_application_updates`. Existing tables change only by added columns, added allowed values, or a relaxed rule. No email body is stored anywhere.

## Changed: `jobs` (002)

| Column | Change | Notes |
|---|---|---|
| `outcome` | NEW text, nullable | `rejected`, `offer` or `closed`; null while the application is open (clarification Q1). |
| `outcome_on` | NEW date, nullable | The email's date, or the date the person set. |

Rules: `outcome_on` is set exactly when `outcome` is. The status column (`status_summary`) shows the outcome first, then a failed round, then the latest round, then the job state. The person can also set or clear the outcome by hand on the job page; that is a change Undo checks (R8).

## Changed: `interview_rounds` (002e)

| Column | Change | Notes |
|---|---|---|
| `from_reading_id` | NEW FK `application_readings`, SET NULL, nullable | The reading that added the round. Undo deletes only such a round, and only while it has no questions or feedback. |

## Changed: `application_readings` (004)

One application email that was read and found to be about the person's own application. It is now any event, not only confirmations, and still holds job fields only.

| Column | Change | Notes |
|---|---|---|
| `kind` | values gain `update` | `confirmation` (004, applied), `update` (any other event), `alert`, `unsure`. |
| `event` | NEW text, nullable | `applied`, `under_review`, `assessment`, `interview`, `round_cleared`, `rejected`, `offer`, `closed`; null for `alert` and `unsure`. |
| `read_by` | values gain `rules`, `correction` | `fixed` (004 readers), `rules` (R3), `correction` (R10), `ai`. |
| `change` | values gain `recorded`, `round_added`, `round_updated`, `outcome_set`, `waiting`, `dismissed` | `left_for_person` stays for 004 rows; new rows use `waiting` with a `reason`. |
| `reason` | NEW text, nullable | Required when `change='waiting'`: `two_jobs`, `no_job`, `no_company`, `not_sure`, `ai_not_job`, `closed_job`. Also set to `earlier_step` on a `recorded` reading, so the job history can say why nothing moved. |
| `candidates` | NEW jsonb array | `[{job_id, title}]` for `two_jobs`; empty otherwise. The API calls `job_id` `job_ref`. |
| `message_key` | NEW text, unique, nullable | SHA-256 hex of the `Message-ID` header (or of sender, `Date:` and subject). Null only on 004 rows. Catches the same email read from both accounts (R9). |
| `subject` | NEW text, nullable, at most 200 | The email's subject, cleaned and cut like other stored text, kept only for job-related emails so Home, the waiting list and the job history can show it (FR-013). Never kept for emails the gate drops. |
| `subject_shape` | NEW text, nullable, at most 200 | The R10 shape, used to find a remembered correction. |
| `round_number` | NEW integer, nullable | The round the email named or the one it changed. |
| `interview_at` | NEW timestamptz, nullable | The interview time read by R5. |
| `after` | NEW jsonb object | What the change set (R8); `before` already exists. |
| `account` | NEW text, nullable | `job_search` or `linkedin` (005): which account it was read from. |

Rule: only job emails (`kind` `confirmation` or `update`) change a job. An `unsure` or `alert` reading can only be `none`, `waiting` or `dismissed` (an AI "not sure" or "not a job email" waits for the person).

State:
- `outcome_set`, `round_added`, `round_updated`, `moved` and `created` go to `undone_at` set, through Undo within 7 days while the job is unchanged since.
- `waiting` goes to `matched`, `round_added`, `outcome_set` (and the rest) when the person links a job, or to `dismissed`.
- Any applied reading goes, through a correction, to Undo plus a new reading row for the corrected event (the old row keeps `undone_at`).

## Changed: `mail_checks` (002c)

| Column | Change | Notes |
|---|---|---|
| `scope` | NEW text, default `all` | `all` (schedule), `alerts` (Explore), `updates` (Home) (R12). |
| `dropped` | NEW integer ≥ 0, default 0 | Emails dropped as not about the person's applications (FR-002, FR-020). |
| `updates_applied` | NEW integer ≥ 0, default 0 | Readings that changed a job automatically. |
| `updates_waiting` | NEW integer ≥ 0, default 0 | Readings left for the person. |

`trigger` values gain `home` (the Home button); `button` stays for Explore.

## Changed: `search_runs` (002)

`mode` gains `mail_updates`; `rule_set_id` becomes nullable, and a check makes it null only when `mode = 'mail_updates'`.

## Changed: `workflow_runs` (platform)

A new partial unique index, `uq_workflow_runs_one_active_mail_updates`, allows one queued or running `mail_updates` run (R12).

## NEW: `mail_corrections`

A correction the person made, remembered for the same sender and subject shape (Key entity "Remembered correction").

| Column | Type | Notes |
|---|---|---|
| `id` | uuid7 PK | |
| `sender` | text, 3..320 | Normalised address. |
| `subject_shape` | text, 1..200 | R10. |
| `answer` | text | `not_job` or one of the events. |
| `from_reading_id` | FK `application_readings`, SET NULL, nullable | The reading it was made on. |
| `created_at` | timestamptz | |

Unique `(sender, subject_shape)`: a newer correction replaces the older one.

## Reused unchanged

- `mail_read_messages` (002c): one row per Gmail message per account. In a single-scope check, an email of the other kind gets no row, so the other scope still reads it (R12).
- `possible_duplicates` (002c FR-023): a job created from a rejection that is close to an existing one.
- `mail_senders` (002c, 004): the `application_update` senders are part of the updates query (R1).
