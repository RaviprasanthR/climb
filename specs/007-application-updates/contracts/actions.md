# Mikasa actions: Application updates from email (007)

## Changed: `start_mail_check`

- **Arguments**: `{scope: "alerts" | "updates" = "alerts", reread_last_day: bool = false}`. `reread_last_day` applies to `alerts` only.
- **Target label**: "your job-alert mail" or "your application emails".
- **Answer**: "Started checking your job-alert mail." or "Started checking your application emails."
- **Refusals**: as today, plus `check_running` ("That check is already running.").
- **Description for the model**: use `updates` when the person asks about replies, rejections, interviews or the status of applications; use `alerts` for new jobs.

## New: `set_outcome` and `clear_outcome`

- **`set_outcome`**: `{job: "job:<id>", outcome: "rejected" | "offer" | "closed", outcome_on?: date}`. It mirrors `PUT /jobs/{job_id}/outcome`.
- **`clear_outcome`**: `{job: "job:<id>"}`. It mirrors `DELETE /jobs/{job_id}/outcome`.
- **Undo**: both go into Mikasa's change record, with Undo, as `mark_applied` and `unmark_applied` do (`actions/job_changes.py`).

No other new action. Undo, correct, resolve and dismiss on readings stay on Home (catalogue exclusions, contracts/rest-api.md).
