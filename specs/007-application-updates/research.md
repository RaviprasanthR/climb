# Research: Application updates from email (007)

No open questions remained in the Technical Context after `/speckit-clarify`. These are the design decisions, each checked against the code on `007-application-updates`.

## R1. Which emails the updates scope fetches

- **Decision**: `mail/domain/updates/query.py` builds `({from:(<confirmation senders>)} OR {<phrases>}) -from:me -in:chats after:<epoch>`.
  - `<phrases>` is a fixed, quoted list of about 45 hiring phrases, matched by Gmail in the subject or the body. Examples: "your application", "thank you for applying", "application received", "application status", "your candidacy", "unfortunately", "not moving forward", "other candidates", "position has been filled", "next round", "next steps", "interview", "assessment", "coding challenge", "take-home", "offer letter", "pleased to offer".
  - `-from:me` keeps the person's own sent mail and replies out.
  - The window and `not_before` (005 R6) are the same as today.
  - **The cap**: the existing 200-email cap applies per query. Known senders are listed first, then the phrase matches, so a flood of newsletters cannot push a known sender's email out. When more remain, the existing `more_remaining` flag shows "more to read, check again" in the summary; unread mail has no already-read record, so the next check picks it up while it is still in the window.
  - The query's re-check in `senders.py` (`_SENDER_QUERY`) gains a second accepted shape, built only from the fixed phrase list and validated addresses, so no text from the sender list can reach Gmail's search language.
- **Rationale**: FR-001 and clarification Q3. Gmail does the matching, so mail without these words is never fetched (Assumptions).
- **Alternatives**: subject only (misses plain-subject rejections; rejected in clarify); every email in the window (reads all mail; rejected in clarify).

## R2. The relevance gate (is it about the person's own application?)

- **Decision**: `gate.py` is a pure scorer over the sender, subject and the first 12 cut lines.
  - **For**: second-person application wording ("your application", "you applied", "your candidacy", "your interview"), a known hiring-system sender domain, and a role-like phrase ("for the … position/role").
  - **Against**:
    - non-job applications ("loan", "credit card", "visa", "passport", "mortgage", "rental", "admission", "scholarship", "grant", "membership", "permit");
    - newsletters and marketing ("webinar", "tips for your interview", "course", "unsubscribe" in the opening lines with no second-person wording);
    - job alerts (the existing `classify` invitation wording, so they still go to Explore, FR-003).
  - The outcome is `job`, `not_job` or `unsure`. `not_job` is dropped and counted (`dropped` on the check), and only the existing already-read record is kept, with no subject (FR-002). `unsure` goes to the AI (R11), never straight to a change.
  - A remembered correction (R10) is looked at before the gate.
- **Hiring-system domains** (hints, not required, FR-005): `greenhouse.io`, `greenhouse-mail.io`, `lever.co`, `hire.lever.co`, `ashbyhq.com`, `myworkday.com`, `workday.com`, `icims.com`, `smartrecruiters.com`, `workablemail.com`, `jobvite.com`, `bamboohr.com`, `recruitee.com`, `teamtailor.com`, `personio.de`, `successfactors.com`, `taleo.net`, `oraclecloud.com`, `breezy.hr`, `jazzhr.com`, `zohorecruit.com`, `freshteam.com`, `darwinbox.in`, `keka.com`, `linkedin.com`, `naukri.com`, `wellfound.com`, `indeed.com`. They are kept as a data list in the module.
- **Rationale**: SC-005 (at least 99% of look-alikes dropped) without AI cost. Privacy: a dropped email's text is never stored or sent.
- **Alternatives**: AI for every candidate (cost, and look-alike text sent to a provider: rejected).

## R3. Which event an email is

- **Decision**: `events.py` holds one ordered table of phrase patterns per event, searched in the subject and the cut opening lines, after quoted text is removed (R6). The first event in this order whose patterns match wins:
  1. **rejected**: "unfortunately", "not (be )?moving forward", "decided to (move|proceed) with other candidates", "will not be progressing", "not selected", "regret to inform", "position has been filled" (when it is about the person's application).
  2. **offer**: "pleased to offer", "offer letter", "extend (you )?an offer", "offer of employment".
  3. **round_cleared** plus **interview**: "(cleared|passed|completed successfully) .* round", "move(d)? (you )?(forward|ahead) to the (next|final) round", "next round". This adds the next round and marks the current one cleared (FR-011).
  4. **interview**: "invite you to (an? )?interview", "schedule (an? |your )?(call|interview)", "interview (scheduled|confirmed|invitation|rescheduled)", "phone screen", "meet the team", "onsite".
  5. **assessment**: "assessment", "coding (challenge|test)", "take-home", "HackerRank", "Codility", "online test".
  6. **under_review**: "under review", "reviewing your application", "being considered", "application status".
  7. **closed**: "(job|position|requisition) (has been )?(closed|cancelled|withdrawn|on hold)", "you (have )?withdrawn".
  8. **applied**: the existing `_CONFIRMED` wording of 004 (`classify.py`).

  Rejection comes first because rejection emails often say "thank you for applying" and "your interview". When nothing matches, or two events from different groups match equally in the subject (for example an interview invitation that also says "unfortunately we had to reschedule"), the email goes to the AI as `unsure`. The reschedule case is caught first by an "interview" phrase in the subject, and a subject event wins over a body event.
- **Rationale**: FR-004, FR-005. One general table, not a template per site, so a new sender or a changed layout still reads (SC-006).
- **Alternatives**: per-site readers (the problem this feature removes); a trained classifier (a new dependency and model files: rejected).

## R4. Company, role and round from general wording

- **Decision**: `parts.py` tries these sources in order and keeps the first value that checks out:
  1. Subject shapes such as "Your application to/for/at <company>", "<role> at <company>", "<company> - <role>", "<company> | <role>", "Application for <role>", "Re: <role> (<company>)".
  2. Body shapes such as "position of <role>", "the <role> (position|role|opening)", "at <company>", "the <company> team", "Thank you for your interest in <company>".
  3. The sender's display name when the address is a hiring system ("Initech Hiring Team <no-reply@greenhouse.io>" gives Initech) or the sender's own domain otherwise (`talent@initech.com` gives Initech).
  4. A round number: "round 2", "second/third/final round", "R2".

  Values are bounded (company 120, role 200) and stripped of the shared words ("team", "careers", "recruiting", "hiring", "talent acquisition"). A role is optional. A company is needed to match; without one the email waits (`no_company`).
- **Rationale**: FR-006, FR-010.

## R5. Interview date, time and time zone

- **Decision**: `when.py` reads, after an interview phrase, these shapes:
  - "12 December", "Dec 12", "December 12th", "12/12" (day first unless the month is over 12), "2026-12-12";
  - weekday names with "this" or "next" relative to the email's date;
  - "15:00", "3 pm", "3:00 PM";
  - a zone: an abbreviation from a fixed map (IST, GMT, UTC, BST, CET, CEST, EST, EDT, PST, PDT, SGT, AEST, JST) or a `UTC+05:30` offset.

  With no stated zone, the email's own `Date:` header offset is used, so a recruiter's "3 pm" stays the recruiter's 3 pm. A year is the next one at or after the email's date. A date that does not read cleanly is left out, and the round is added with no time (edge case). There is no calendar and no new dependency.
- **Rationale**: FR-006, US2-AS2. The person's time zone setting does not exist; the header offset is the honest default.

## R6. Quoted replies and threads

- **Decision**: `quoted.py` cuts the text at the first quote marker before any reading: "On <date> … wrote:", "-----Original Message-----", "From: … Sent: …", "Begin forwarded message", or a run of lines starting with ">". It then applies the existing personal-data cut (`cut.py`), which gains markers for "Salary expectation", "Notice period", "Current CTC", "Date of birth", "Address", "LinkedIn profile".
- **Rationale**: the edge case where quoted earlier messages do not trigger their events again; FR-008.

## R7. Applying an event to a job (`search/application/updates.py`)

- **Decision**: one use case `apply_update(store, update, now) -> UpdateOutcome`. For `applied` it calls the existing `record_application`, so 004's matching and job creation are unchanged. For other events it works in four steps.
  - **Match** (FR-010): the posting link or platform job id, then the company plus a similar title (the existing `_similar` and `SAME_POSTING_TITLE_MIN`). When the email names no role, the company alone matches when exactly one of the person's jobs at that company is in the pipeline without an outcome. Two matches wait (`two_jobs`). No match:
    - for a `rejected` event, a new job is created with outcome rejected (clarification Q5);
    - for any other event it waits (`no_job`).
  - **Stage rank** (FR-012): applied 0, under_review 1, assessment 2, interview 3 (also round_cleared), outcome 4. The job's rank is its outcome if set, else 3 when it has rounds, else the highest event recorded on it, else 0.
    - An event with a lower rank than the job's is recorded with change `recorded` and no stage change.
    - An event on a job with an outcome is never applied and waits (`closed_job`), except a second email for the same outcome, which is recorded.
  - **Changes**:
    - `under_review` and `assessment` record a step (change `recorded`).
    - `interview` updates the job's open scheduled round in place: a new time when stated, the kind when it was `other`. Change `round_updated`. When there is no open round, or the email names a round number above every existing one, it adds a round. Change `round_added`.
    - `round_cleared` marks the open round cleared and then adds the next round.
    - `rejected` sets `outcome='rejected'` and `outcome_on`, and marks the open round failed.
    - `offer` sets `outcome='offer'`; the open round, if any, is marked cleared.
    - `closed` sets `outcome='closed'`.
  - **Before and after**: each change keeps `before` (the job's outcome, dates and the rounds it touched with their fields) and `after` (the same fields after), for Undo (R8).
- **Rationale**: FR-009..FR-012, FR-015, FR-016; clarification Q1 (an outcome field, not a stage).
- **Alternatives**: a full event-sourced history table (more than needed: readings already are the history).

## R8. Undo

- **Decision**: The existing reading-based Undo (004 R5) is extended. Undo is allowed within 7 days when the job still equals the reading's `after` for the fields it touched. It then writes `before` back: it restores the outcome, deletes a round it added (only if the round has no questions or feedback since), and puts a changed round's fields back.
  - Otherwise it answers `409 changed_since` with the field that changed.
  - Undo of a created job uses the existing `has_work` rule.
  - An undone reading stays in the read records, so later checks do not apply it again (US2-AS5).
- **Rationale**: FR-013, SC-007.

## R9. The same email once, and one job per application

- **Decision**:
  - `application_readings` gains `message_key`: the SHA-256 of the email's `Message-ID` header, or of the sender, `Date:` and subject when the header is missing. It is unique.
  - Gmail message ids differ between the two connected accounts, so the existing `provider_message_id` cannot catch the same email read twice. `message_key` can. A second reading with the same key changes nothing and is counted as already read (FR-014).
  - Quoted text is cut (R6).
  - Job duplicates: an `applied` email goes through 004's matching, which already resolves the job board's and the hiring system's confirmations to one job (FR-017). Other events never create jobs except `rejected` (Q5), and that path matches first, so a later search finding the same posting is caught by 002c's duplicate check (`possible_duplicates`).
- **Rationale**: SC-003, FR-014..FR-017.

## R10. Remembered corrections

- **Decision**:
  - **The table**: `mail_corrections(sender, subject_shape, answer)`. `answer` is `not_job` or an event, and `(sender, subject_shape)` is unique.
  - **The shape** (`shape.py`): the subject in lower case, with digits replaced by `#`, the matched company and role words replaced by `<company>` and `<role>`, quoted parts and `re:`/`fwd:` removed, and spaces folded.
  - **When it is used**: a correction is looked at before the gate and the reader. `not_job` drops the email; an event replaces the reader's event.
  - **How it is made**: "Not a job email" or "It was a <event>" on a reading undoes the reading's change, applies the corrected one (when it is an event), and saves the correction.
  - **Settings**: Settings → Gmail lists the corrections, and each can be removed (FR-019).
- **Rationale**: US4, SC-008. The shape is derived from a job email the person chose to correct, so storing it is the person's choice (FR-002 covers emails dropped by Climb).

## R11. The AI step

- **Decision**: `read_application_email` v2 (`fast`).
  - **Input**: the cut, quote-free text, through the existing quarantined path (sanitised, delimited, length-bounded).
  - **Output**: `{kind: update|alert|not_job|unsure, event, company, role, round_number, interview_at_text}`.
  - **Checks in code**: `company` and `role` must be words of the email; `interview_at_text` is re-read by `when.py`, and the AI's date is never trusted directly.
  - **When it is used**: for emails the gate calls `unsure`, emails with no event, and two-group conflicts.
  - **No key or not sure**: the email waits (`not_sure`), and nothing changes (FR-007).
  - **The AI says `not_job`**: the email is not dropped silently. It waits with the reason `ai_not_job`, showing sender, date and subject, so the person can see and undo the AI's decision (constitution I: an AI decision that hides data records a visible reason and is undoable). Dismiss confirms it, and "Add" or a corrected event applies it. Only rule-based drops (`gate.py`) are counted without a record, because they are deterministic and never involve the AI. An email the AI judges `alert` goes to the alert path.
  - **The eval**: the new `application_updates` eval holds 60 synthetic cases, mixed events and look-alikes. Its gates are event accuracy of at least 0.95 on the cases sent to the AI, and no wrong job events on look-alikes. It also runs the whole corpus (rules first, AI for what they cannot place) and gates the combined event accuracy at 0.98 (SC-001 with AI).
- **Rationale**: Constitution III and IV, and SC-001 with AI.

## R12. Two buttons and the updates lock

- **Decision**:
  - **The scope**: `mail_checks` gains `scope` (`all`, `alerts` or `updates`). `POST /mail/checks` takes `{scope}`: Explore sends `alerts` and Home sends `updates`. The schedule sends `all`, and the Settings button is removed (Q2). Mikasa's `start_mail_check` gains a `scope` argument (contracts/actions.md).
  - **What each scope reads**:
    - `alerts` lists only alert senders.
    - `updates` uses the R1 query.
    - `all` runs both queries, one after the other, per account.
  - **Emails of the other kind**: in a one-scope check, an email of the other kind is left unread (no already-read record), so the other scope still sees it.
  - **The lock**: an `updates` check is a search run of a new mode `mail_updates`. It is run by the same check workflow, registered a second time under the workflow name `mail_updates`, and gets its own partial unique index `uq_workflow_runs_one_active_mail_updates`, the same shape as the existing `uq_workflow_runs_one_active_mail_check`. The one-active-search lookup (`SearchRunsRepo.active`) skips this mode. So "Check for updates" runs while a search or an alerts check runs, and a second press shows the running one (FR-023).
  - **Approved rules**: an updates check does not need approved search rules, because it never adds to Explore, so `search_runs.rule_set_id` becomes nullable for this mode only.
  - **Two checks together**: when both run at once, the unique `provider_message_id` and `message_key` stop double work (FR-014).
  - **Progress**: the existing search-run progress events, so Home shows progress the way Explore does.
- **Rationale**: FR-022, FR-023, US6.
- **Alternatives**: a second workflow type (a duplicate check loop: rejected); one shared lock (the updates button would be refused while any search runs, against FR-023).
