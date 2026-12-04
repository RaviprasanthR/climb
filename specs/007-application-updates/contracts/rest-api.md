# REST API changes: Application updates from email (007)

All under `/api/v1`. Errors use the existing problem format, with the `reason` codes below. Nothing here sends anything.

## Mail checks (changed, 002c)

- `POST /mail/checks` takes the body `{scope?: "alerts" | "updates", reread_last_day?: bool}` and answers `202 {search_run_id}`.
  - With no scope, it is `alerts`, as the Explore button always was.
  - `updates` does not need approved search rules, and it runs while a search or an alerts check runs.
  - `409 check_running`: a check of the same scope is already queued or running. The answer carries its `search_run_id`, so the page can show it.
  - `409 not_connected` and `409 needs_reconnect` are unchanged.
  - `409 search_running` and `409 rules_not_approved` now apply only to `alerts`.
- `GET /mail/checks/latest?scope=alerts|updates` → `200 {search_run_id, scope, started_at, ended, listed, read, dropped, updates_applied, updates_waiting} | null`. It feeds the result line under each button.

## Application readings (changed, 004)

- `GET /mail/applications?unseen=true|false&waiting=true|false` → `200 [...]`, newest first. Each item has the 004 fields plus:
  - `event`, `change`, `reason`, `candidates: [{job_ref, title}]`;
  - `round_number`, `interview_at`, `outcome`;
  - `sender`, `subject`, `subject_shape`, `read_by`, `account`.
  - `reason` is one of `two_jobs`, `no_job`, `no_company`, `not_sure`, `ai_not_job`, `closed_job` (waiting) or `earlier_step` (recorded).
- `GET /mail/applications/notice` → `200 {changed, waiting}`: unseen readings that changed a job, and readings waiting for the person (Home).
- `POST /mail/applications/seen` → `204` (unchanged).
- `POST /mail/applications/{id}/undo` → `200 {job_ref | null}`.
  - `409 undo_expired`.
  - `409 changed_since` with `field` (`outcome`, `round`, `state`).
  - `404 not_found`.
- `POST /mail/applications/{id}/resolve` takes the body `{job_ref}` or `{add_as_new: true}` (the latter only for applied and rejected) and answers `200 {change}`. It works for `waiting` readings and for 004 `left_for_person` readings.
  - `409 already_resolved`.
  - `422 cannot_create`: `add_as_new` for an event that cannot create a job (Q5).
- `POST /mail/applications/{id}/dismiss` → `204`. It is for a `waiting` reading, which becomes `dismissed`. `409 already_resolved`.
- `POST /mail/applications/{id}/correct` takes the body `{answer: "not_job" | <event>}` and answers `200 {new_reading_id | null, change, undone}`. It undoes the reading's change, applies the corrected event (if any), and saves a remembered correction (R10).
  - `409 changed_since`, as Undo.
  - After 7 days the correction is still saved, but nothing is undone: the answer has `undone: false`.

## Remembered corrections (new)

- `GET /mail/corrections` → `200 [{id, sender, subject_shape, answer, created_at}]`.
- `DELETE /mail/corrections/{id}` → `204`; `404 not_found`.

## Jobs (changed)

- Pipeline rows and the job detail gain `outcome` and `outcome_on`. `status` (the status column) can now be `rejected`, `offer` or `closed`, and these win over rounds.
- `PUT /jobs/{id}/outcome` takes `{outcome: "rejected" | "offer" | "closed", outcome_on?: date}` and answers `200` with the job detail; `DELETE /jobs/{id}/outcome` clears it. These follow the `/jobs/{id}/applied` pattern, so the person can set or clear the outcome by hand.
- `GET /jobs/{id}/updates` → `200 [{reading_id, event, change, received_at, sender, undone}]`: the job's email history (FR-013).

## Removed

- None at the API. The Settings → Gmail check button is removed in the frontend only (clarification Q2). The endpoint stays for Explore and Home.

## Actions catalogue

Every new endpoint gets an entry in `actions/catalogue.py`, the existing guard that each endpoint is either a Mikasa action or excluded with a reason:
- `undo`, `resolve`, `dismiss` and `correct` are excluded, as 004's are: they are done on Home.
- `GET /mail/checks/latest` is excluded.
- `GET` and `DELETE /mail/corrections` are excluded: they live in Settings.
- `PUT` and `DELETE /jobs/{id}/outcome` are mirrored by the new Mikasa actions `set_outcome` and `clear_outcome` (contracts/actions.md).
