---
description: "Task list for 007-application-updates"
---

# Tasks: Application updates from email

**Input**: Design documents from `specs/007-application-updates/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/actions.md](contracts/actions.md), [quickstart.md](quickstart.md).

**Tests**: **Mandatory** (constitution V). Every test name carries the FR, SC, US or EC id it verifies. Every task is one red → green → refactor cycle and **one commit**, made when Ravi says so, with the commit skill. All fixtures are synthetic (Jane Doe, Initech, Acme), never the maintainer's real emails.

**Organization**:
- Setup, then Foundational (migration, the synthetic corpus, quoted-text cut, the message key).
- US1 (find and understand any application email), US2 (apply it to the job automatically), US3 (no duplicates, no backward moves, waiting list). These three P1 stories make the MVP.
- Then US4 (corrections), US6 (two buttons), US5 (check summary), Polish.
- Implementation pauses for Ravi's review at the end of every phase.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US6 from spec.md; Setup, Foundational and Polish tasks have no story label
- Paths: `mail/…`, `search/…`, `actions/…`, `prompts/…` = `backend/src/climb/…`; tests under `backend/tests/…`; frontend under `frontend/src/…`
- Frontend: format new code with `--no-semi --single-quote --print-width 100`; never run plain `prettier --write` on existing files. After an API change run `npm run gen:api` in `frontend/` and commit `backend/openapi.json` and `frontend/src/api/schema.d.ts` with the task.
- The no-send scanner bans `.delete()`/`.post()`/`.put()`/`.patch()` method-call names in scanned packages; name repo methods `remove`, `clear_*`, `set_*`, `save`.
- After each phase rebuild the dev stack: `docker compose -p job-agent up --build -d`, then wait for `/api/v1/health`. Playwright runs only on the isolated `hiretitan-e2e` project, never against dev.

---

## Phase 1: Setup

- [X] T001 Record the baseline on `007-application-updates`: backend suite, ruff, ruff format, mypy --strict, lint-imports, frontend tests, eslint and build all green. Note the counts in `docs/CONTEXT.md`.

---

## Phase 2: Foundational (blocking prerequisites)

- [X] T002 Write the migration `backend/alembic/versions/0034_application_updates.py`, with models exactly as in data-model.md:
  - **`jobs`**: `outcome` (text, nullable, `rejected` | `offer` | `closed`) and `outcome_on` (date, nullable), with the check "`outcome_on` is set exactly when `outcome` is".
  - **`interview_rounds`**: `from_reading_id` (FK `application_readings`, SET NULL, nullable).
  - **`application_readings`**:
    - `kind` gains `update`; `read_by` gains `rules` and `correction`; `change` gains `recorded`, `round_added`, `round_updated`, `outcome_set`, `waiting`, `dismissed`.
    - New columns: `event` (nullable; `applied`, `under_review`, `assessment`, `interview`, `round_cleared`, `rejected`, `offer`, `closed`), `reason` (nullable; `two_jobs`, `no_job`, `no_company`, `not_sure`, `ai_not_job`, `closed_job`, `earlier_step`; required when `change='waiting'`), `subject` (text, nullable, at most 200; job emails only), `candidates` (jsonb array, default `[]`), `message_key` (text, unique, nullable), `subject_shape` (text, nullable, at most 200), `round_number` (integer, nullable, ≥ 1), `interview_at` (timestamptz, nullable), `after` (jsonb object, default `{}`), `account` (nullable, `job_search` | `linkedin`).
    - Relax `change_only_confirmed` so that `kind IN ('confirmation','update') OR change IN ('none','waiting','dismissed')` (an AI "not sure" or "not a job email" is an `unsure` reading that waits or is dismissed).
  - **`mail_checks`**: `scope` (`all` | `alerts` | `updates`, default `all`) and `dropped`, `updates_applied`, `updates_waiting` (integer ≥ 0, default 0); `trigger` gains `home`.
  - **`search_runs`**: `mode` gains `mail_updates`; `rule_set_id` becomes nullable, with the check "`rule_set_id IS NOT NULL OR mode = 'mail_updates'`".
  - **`workflow_runs`**: the partial unique index `uq_workflow_runs_one_active_mail_updates`, the same shape as `uq_workflow_runs_one_active_mail_check`.
  - **New table `mail_corrections`**: `sender` text 3..320, `subject_shape` text 1..200, `answer` `not_job` or an event, `from_reading_id` FK SET NULL, unique `(sender, subject_shape)`.

  Tests first: `tests/integration/test_migration_0034.py` (upgrade, downgrade, and each check constraint rejecting a bad value). Models go in `mail/infra/models.py`, `search/infra/models.py` and `platform/runtime/infra/models.py`.
- [X] T003 [P] Build the synthetic corpus `backend/tests/fixtures/application_emails/`, with one YAML file per case and a loader `tests/fixtures/application_emails/__init__.py`.
  - Each case has: sender with display name, subject, `Date:` with offset, `Message-ID`, body text, and an `expected` block: `job` or `not_job`, event, company, role, round, interview time, and the seeded job it must land on (SC-002).
  - **Application emails**: at least 150, from at least 20 hiring systems (the R2 domain list plus plain company domains and a recruiter on a personal address). They cover every event, the same site in three layouts (SC-006), replies with quoted earlier messages, and a forwarded copy.
  - **Look-alikes**: at least 100 (loan, visa, passport, admission, scholarship, rental, membership, interview-tips newsletters, courses, job alerts from LinkedIn, Indeed and Naukri), each with `not_job` or `alert`.
  - **Multi-email applications**: 10, each a list of cases for one application, for SC-003 and SC-004.
  - **Personal data**: Jane Doe's name, email, phone, a file name and screening answers sit in 15 cases below the job part.

  Tests: `tests/unit/mail/test_fixtures_synthetic.py` is extended. It checks that no real names or addresses appear, that the counts meet the minimums, and that every event and hiring system is present.
- [X] T004 [P] Write the quoted-text cut `mail/domain/updates/quoted.py`, which cuts at "On … wrote:", "-----Original Message-----", "From: … Sent:", "Begin forwarded message" and runs of `>` lines (R6). Extend `mail/domain/confirmations/cut.py` with the markers "Salary expectation", "Notice period", "Current CTC", "Date of birth", "Address", "LinkedIn profile" (FR-008). Tests: `tests/unit/mail/updates/test_quoted.py` and `tests/unit/mail/test_confirmation_cut.py` (EC thread, FR-008).
- [X] T005 [P] Write the message key `mail/domain/updates/key.py`: SHA-256 hex of the `Message-ID` header, else of sender, `Date:` and subject (R9). Pass the raw headers through `mail/domain/mime.py` `Flat` if they are not already there. Tests: `tests/unit/mail/updates/test_key.py` (FR-014).

**Checkpoint**: migration applied on the dev stack; the corpus loads; Ravi glances at a sample of the corpus.

---

## Phase 3: User Story 1 - Any application email is found and understood (P1) 🎯 MVP

**Goal**: every application email is found, whatever the sender, and placed as an event with company and role; look-alikes are dropped and nothing of them is stored. **Independent test**: quickstart scenarios 1, 2 and 9 (until T035, press the Explore button, which runs the `all` scope).

- [X] T006 [P] [US1] Write the updates query `mail/domain/updates/query.py`, which builds `({from:(<confirmation senders>)} OR {<phrases>}) -from:me -in:chats after:<epoch>` from the fixed phrase list (R1). It honours the window and `not_before`. Extend the re-check in `mail/domain/senders.py` (`_SENDER_QUERY`) to accept this second shape only, and extend `mail/infra/fake_gmail.py` `parse_query` to understand the same shape (an OR of senders and quoted phrases, `-from:me`, `-in:chats`, `after:`) and still refuse anything else. Tests: `tests/contract/mail/test_fake_gmail_updates_query.py` and `tests/unit/mail/updates/test_query.py`. They cover the phrases, `-from:me`, the window, that no sender text can inject search operators, and that the re-check refuses anything else (FR-001, R1).
- [X] T007 [P] [US1] Write the relevance gate `mail/domain/updates/gate.py`, which returns `job`, `not_job` or `unsure` from the sender, subject and first 12 cut lines. It weighs second-person application wording, the hiring-system domain list, non-job application words, newsletter wording, and the existing invitation wording from `confirmations/classify.py` (R2). Tests: `tests/unit/mail/updates/test_gate.py` (FR-002, FR-003).
- [X] T008 [P] [US1] Write the event reader `mail/domain/updates/events.py`, with the ordered pattern table and precedence of R3. A subject event wins over a body event, and a tie between groups gives `unsure`. Tests: `tests/unit/mail/updates/test_events.py`, including rejection emails that say "thank you for applying" and "your interview", and a reschedule saying "unfortunately" (FR-004, FR-005).
- [X] T009 [P] [US1] Write the parts reader `mail/domain/updates/parts.py`: company, role and round number from subject shapes, body shapes, the display name on a hiring-system address, and the sender's own domain. It strips the shared words, and caps company at 120 and role at 200 (R4). Tests: `tests/unit/mail/updates/test_parts.py` (FR-006, EC personal address).
- [X] T010 [P] [US1] Write the interview time reader `mail/domain/updates/when.py`, covering the date shapes, weekday words, times, the zone map and `UTC±hh:mm` offsets. With no stated zone it uses the `Date:` header offset; a year is the next at or after the email's date; anything unclear gives no time (R5). Tests: `tests/unit/mail/updates/test_when.py` (FR-006, EC no date, EC time zone).
- [X] T011 [US1] Write `mail/domain/updates/read.py`, which composes `quoted → cut → gate → events → parts → when` into `ReadUpdate(kind, event, company, role, round_number, interview_at, subject_shape=None)`. The existing fixed readers run first when they apply, and give `event='applied'`. Corpus test: `tests/unit/mail/updates/test_corpus.py` runs every corpus case without AI and prints recall and precision per event and per hiring system. It asserts:
  - at least 95% of application emails have the right event (SC-001);
  - at least 99% of look-alikes are dropped or alert (SC-005);
  - all three layouts of the same site are read (SC-006).
- [X] T012 [US1] Write `read_application_email` v2 in `prompts/read_application_email/v2/` (schema `{kind: update|alert|not_job|unsure, event, company, role, round_number, interview_at_text}`) and update `mail/workflow/ai_read.py`.
  - It is called only for gate `unsure`, no event, or a group tie.
  - Company and role must be words of the email.
  - `interview_at_text` is re-read by `when.py`.
  - No key or not sure means `waiting/not_sure`.
  - An AI answer of `not_job` is not dropped: it waits with `ai_not_job` and its subject, so the person can see and undo it (constitution I, R11).

  Tests: `tests/workflow/mail/test_ai_update_reader.py` with the fake LLM (FR-007, constitution III/IV).
- [X] T013 [P] [US1] Write the eval `backend/evals/application_updates/` (runner, 60 synthetic cases taken from the corpus's hard ones, gates of event accuracy ≥ 0.95 and no job event on a look-alike, and a whole-corpus run gated at ≥ 0.98 combined accuracy, SC-001 with AI) and register it in `backend/evals/run.py`. Tests: `tests/unit/evals/test_application_updates_eval.py` covers the case files and the scorer (R11).
- [X] T014 [US1] Route updates in the check, in `mail/workflow/check.py`.
  - The `all` scope (the schedule) also lists the updates query per account, known senders first, then the phrase matches, each capped at 200; `more_remaining` shows when more are left (R1).
  - An email from a sender not on any list is allowed in the updates path, as platform `other`.
  - `not_job` is dropped: there is an already-read record with no subject, and `dropped += 1`.
  - `alert` goes to the alert path as today.
  - `job` gives a `ReadUpdate` for the tracker (US2). Until US2, it is stored as a reading with `change='none'`.

  Tests: `tests/workflow/mail/test_check_updates.py` with the fake Gmail and the corpus. It covers the counts, the unknown sender, that no LLM call happens for rule-placed emails, and that a look-alike's subject, sender and text appear in no table (FR-001..FR-003, SC-001, SC-005).
- [X] T015 [P] [US1] Write the privacy test `tests/security/mail/test_update_private.py`. After a check over the corpus, no stored row and no recorded AI request contains Jane Doe's name, email, phone, file name or screening answers, or any rule-dropped look-alike's subject (FR-002, FR-008). The stored subject of a job email is cleaned, cut and at most 200. The test also asserts that the `mail` updates package imports no HTTP client, so no link is ever opened (FR-021).

**Checkpoint**: rebuild; Ravi reviews the corpus score report (US1).

---

## Phase 4: User Story 2 - The right job is updated automatically (P1) 🎯 MVP

**Goal**: an understood email that matches one job changes it at once; every change is on Home with Undo. **Independent test**: quickstart scenarios 3 and 4 (until T035, press the Explore button, which runs the `all` scope).

- [X] T016 [P] [US2] Add the outcome to the status. `search/domain/interviews.py` `status_summary(job_state, rounds, outcome)` shows the outcome first, then a failed round, then the latest round, then the state. Pipeline rows and the job detail expose `outcome` and `outcome_on`, and `npm run gen:api` is run. Tests: `tests/unit/search/test_interviews_status.py` and `tests/api/search/test_job_outcome_fields.py` (Q1).
- [X] T017 [P] [US2] Let the person set the outcome by hand: `PUT /jobs/{job_id}/outcome {outcome, outcome_on?}` and `DELETE /jobs/{job_id}/outcome` in the jobs router, plus the Mikasa actions `set_outcome` and `clear_outcome` in `actions/job_changes.py`, mirroring those endpoints with change records (contracts/actions.md). Run `npm run gen:api`. Tests: `tests/api/search/test_job_outcome_api.py` and `tests/unit/actions/test_outcome_actions.py`.
- [X] T018 [US2] Write the tracker `search/application/updates.py` `apply_update(store, update, now) -> UpdateOutcome` (R7).
  - `applied` goes through `record_application`.
  - Matching (FR-010): link or platform id, then company plus a similar title, then company alone when exactly one open pipeline job is there and no role is named.
  - Changes: `under_review` and `assessment` give `recorded`; `interview` gives `round_added` (kind from the wording, else `other`; `scheduled_at` from `interview_at`; `from_reading_id`); `round_cleared` clears the open round and adds the next; `rejected` sets the outcome and fails the open round; `offer` sets the outcome and clears the open round; `closed` sets the outcome.
  - It keeps `before` and `after`.
  - A `rejected` event with no match creates a job with the outcome rejected (Q5).

  Write the store port and the SQL adapter in `search/infra/updates_store.py`. Tests: `tests/integration/search/test_updates.py` (FR-009, FR-011, US2-AS1..4).
- [X] T019 [US2] Wire the tracker into the check: `mail_wiring.py` gives the check an updates port; `check.py` sends each `job` reading to it, and the reading is stored with `event`, `change`, `before`, `after`, `message_key` and `account` (`subject_shape` is filled from T030 on). Tests: `tests/workflow/mail/test_check_applies_updates.py` (FR-009, SC-009).
- [X] T020 [US2] Extend Undo for update readings in `search/application/updates.py` `undo_update` and `mail/api/applications.py`.
  - It is allowed while the job equals `after` for the touched fields.
  - It restores the outcome, deletes an added round only while it has no questions or feedback, and restores a changed round.
  - Otherwise it answers `409 changed_since` with `field`.
  - An undone reading is never re-applied by a later check.

  Tests: `tests/integration/search/test_updates_undo.py` over every event, and `tests/api/mail/test_applications_api.py` (FR-013, SC-007, US2-AS5/6).
- [X] T021 [US2] Update the readings API in `mail/api/applications.py`.
  - `GET /mail/applications` items gain `event`, `change`, `reason`, `candidates`, `round_number`, `interview_at`, `outcome`, `sender`, `subject`, `subject_shape`, `read_by` and `account`.
  - `GET /mail/applications/notice` answers `{changed, waiting}`.
  - Add `GET /jobs/{job_id}/updates`.
  - Add catalogue exclusions in `actions/catalogue.py`.
  - Run `npm run gen:api`.

  Tests: `tests/api/mail/test_applications_api.py` and `tests/api/search/test_job_updates_api.py` (FR-013).
- [X] T022 [US2] Frontend:
  - The Home updates notice in `features/home/ApplicationsNotice.tsx` lists each change in a plain line ("Initech, Backend Engineer: rejected"), each with Undo.
  - The pipeline status column (`features/explore/PipelinePage.tsx`) shows Rejected, Offer or Closed.
  - The job page (`features/jobs/JobDetailPage.tsx`) gets an outcome control and an "Updates from email" history.

  Tests: `features/home/ApplicationsNotice.test.tsx`, `features/explore/PipelinePage.test.tsx` and `features/jobs/JobDetailPage.test.tsx` (FR-013, Q1).

**Checkpoint**: rebuild; Ravi reviews automatic updates and Undo (US2).

---

## Phase 5: User Story 3 - No duplicates, no wrong moves (P1) 🎯 MVP

**Goal**: one job per application, each email applied once, never backwards; anything uncertain waits. **Independent test**: quickstart scenarios 5 and 6.

- [X] T023 [US3] Apply each email once, in `check.py` and `mail/infra/repos.py`. A reading whose `message_key` already exists, for example from the other account or a later check, changes nothing and counts as already read. Tests: `tests/workflow/mail/test_same_email_twice.py`, covering the same email in both fake accounts and in a later check (FR-014).
- [X] T024 [US3] Add the stage rank in `search/application/updates.py`.
  - The ranks are applied 0, under_review 1, assessment 2, interview and round_cleared 3, outcome 4.
  - A lower-rank event gives `recorded`, with the reason `earlier_step` shown in the job history (it does not wait, FR-012).
  - Any event on a job with an outcome waits with `closed_job`, except the same outcome again, which gives `recorded`.

  Tests: `tests/integration/search/test_updates_rank.py` (FR-012, SC-004, US3-AS5/6).
- [X] T025 [US3] Make one round per interview, in `search/application/updates.py`.
  - An `interview` event with an open scheduled round updates it in place (`round_updated`: the new time, and the kind when it was `other`).
  - It adds a round only when there is no open round, or when the email names a higher round number.
  - A reminder or a calendar confirmation with the same time gives `recorded`.

  Tests: `tests/integration/search/test_updates_rounds.py` (FR-016, US3-AS4, EC no date then date).
- [X] T026 [US3] Add the waiting reasons and the person's choice.
  - The tracker answers `waiting` with `two_jobs` (with `candidates`), `no_job` (events that cannot create a job, Q5), `no_company` or `not_sure`.
  - `POST /mail/applications/{id}/resolve {job_ref | add_as_new}` applies the event to the chosen job. `add_as_new` is allowed only for applied and rejected; otherwise it answers `422 cannot_create`.
  - `POST /mail/applications/{id}/dismiss` makes the reading `dismissed`.
  - Add catalogue exclusions and run `npm run gen:api`.

  Tests: `tests/integration/search/test_updates_waiting.py` and `tests/api/mail/test_applications_resolve_api.py` (FR-010, FR-015, US3-AS8, EC recruiter cold message).
- [X] T027 [US3] Write the multi-email order test `tests/workflow/mail/test_multi_email_applications.py`. Every multi-email application of the corpus is read in 5 shuffled orders over two checks and both accounts. It asserts:
  - no duplicate job and no duplicate round (SC-003);
  - no backward move and no reopened job (SC-004);
  - the LinkedIn and hiring-system confirmations land on one job (FR-017);
  - across every corpus email with a seeded job, at least 99% change the right job with the right event (SC-002).
- [X] T028 [US3] Frontend: the waiting list on Home in `features/home/`. Each waiting email shows its sender, subject shape, date and reason, with "This is the job" (a job picker, or the listed candidates), "Add as new" (applied and rejected only) and Dismiss. Tests: `features/home/WaitingUpdates.test.tsx` (US3-AS8, US5-AS1).

**Checkpoint**: rebuild; Ravi reviews duplicates and the waiting list (US3). Setup to Phase 5 is the MVP and is mergeable alone.

---

## Phase 6: User Story 4 - Corrections teach Climb (P2)

**Goal**: a correction undoes the wrong change, applies the right one, and is remembered for that sender and subject shape. **Independent test**: quickstart scenario 7.

- [X] T029 [P] [US4] Write the subject shape `mail/domain/updates/shape.py`: lower case, digits as `#`, the company and role found replaced by `<company>` and `<role>`, `re:`/`fwd:` and quoted parts removed, spaces folded, at most 200 (R10). Tests: `tests/unit/mail/updates/test_shape.py`.
- [X] T030 [US4] Use corrections in the check. A `mail_corrections` repo goes in `mail/infra/repos.py`; `check.py` stores `subject_shape` on every reading and looks up `(sender, subject_shape)` before the gate. `not_job` drops the email; an event replaces the reader's, with `read_by='correction'`. Tests: `tests/workflow/mail/test_corrections_in_check.py` (FR-019, SC-008).
- [X] T031 [US4] Write `POST /mail/applications/{id}/correct {answer}` in `mail/api/applications.py`. It undoes the reading's change, refusing with `409 changed_since` as Undo does, applies the corrected event as a new reading, and saves the correction. After 7 days it only saves the correction (`undone: false`). Also write `GET /mail/corrections` and `DELETE /mail/corrections/{id}` in `mail/api/corrections.py`. Add catalogue exclusions and run `npm run gen:api`. Tests: `tests/api/mail/test_corrections_api.py` (FR-018, FR-019, US4-AS1..3).
- [X] T032 [US4] Frontend: "Not a job email" and "It was a …" (the event choices) on each notice line and in the job history; Settings → Gmail lists remembered corrections, each with Remove (`features/settings/`). Tests: `features/home/ApplicationsNotice.test.tsx` and `features/settings/Corrections.test.tsx` (US4).

**Checkpoint**: rebuild; Ravi reviews corrections (US4).

---

## Phase 7: User Story 6 - A refresh button for each job (P2)

**Goal**: "Check for updates" on the pipeline page reads application emails only and runs beside a search; the Explore button reads alerts only; Settings has no check button. **Independent test**: quickstart scenario 8.

- [X] T033 [US6] Add the scopes and the updates lock.
  - `mail/application/ports.py` `CheckRuns.start(scope=...)`.
  - `mail_wiring.py` `SqlCheckRuns.start`:
    - `alerts` keeps today's rules (approved rules, the one-search lock).
    - `updates` creates a `mail_updates` search run with no rule set, under the workflow name `mail_updates` (the same check workflow registered twice).
    - A running check of the same scope answers `check_running` with its `search_run_id`.
  - `SearchRunsRepo.active` skips `mail_updates`.
  - `check.py`: in a single-scope check, an email of the other kind gets no already-read record.

  Tests: `tests/integration/mail/test_check_scopes.py` covers an updates check during a search and during an alerts check, a second press, the other kind left unread, and the schedule reading both (FR-022, FR-023, US6-AS1..4).
- [X] T034 [US6] Extend the API and Mikasa.
  - `POST /mail/checks {scope}` in `mail/api/checks.py`: no scope means `alerts`; `409 check_running`; `trigger='home'` for updates.
  - `GET /mail/checks/latest?scope=`.
  - `start_mail_check` gains `scope` in `actions/risky_jobs.py`, with the new labels and answers.
  - Run `npm run gen:api`.

  Tests: `tests/api/mail/test_checks_api.py` and `tests/unit/actions/test_start_mail_check_scope.py` (contracts).
- [X] T035 [US6] Frontend:
  - A "Check for updates" button with progress on `features/explore/PipelinePage.tsx`.
  - The Explore check in `features/explore/SearchPanel.tsx` sends `scope: 'alerts'`.
  - The check button and its reread option are removed from `features/settings/GmailSection.tsx`, and their tests are updated.
  - A second press shows the running check.

  Tests: `features/explore/PipelinePage.test.tsx`, `features/explore/SearchPanel.test.tsx` and `features/settings/GmailSection.test.tsx` (US6, Q2).

**Checkpoint**: rebuild; Ravi reviews the two buttons (US6).

---

## Phase 8: User Story 5 - The person can see what was read (P3)

**Goal**: a check's summary shows found, applied, waiting and dropped counts, and links each waiting email. **Independent test**: US5-AS1.

- [ ] T036 [US5] Count the outcomes. `check.py` `_finish` and `MailChecksRepo.finish` store `dropped`, `updates_applied` and `updates_waiting`, and the search history summary for a mail check returns them. Tests: `tests/workflow/mail/test_check_counts.py` (FR-020).
- [ ] T037 [US5] Frontend: the result line under "Check for updates" ("12 emails: 3 updated jobs, 1 waits for you, 8 not about your applications"), with the waiting count linking to the waiting list, and the same counts in the search history summary of a mail check. Tests: `features/explore/PipelinePage.test.tsx` and the search history summary test (US5-AS1).

**Checkpoint**: rebuild; Ravi reviews the summary (US5).

---

## Phase 9: Polish & cross-cutting

- [ ] T038 Write the Playwright journey `frontend/e2e/application-updates.spec.ts`. Corpus emails go in the fake Gmail folder through `frontend/e2e/prepare.mjs`. The journey runs: "Check for updates", then a rejection applied, then Undo, then a waiting email linked to a job, then "Not a job email", then the Explore button reading alerts only. Run it on `hiretitan-e2e` only.
- [ ] T039 [P] Write the docs: `docs/user-guide/application-updates.md` (what is read, what changes, Undo, corrections, the two buttons), a section in `docs/architecture.md`, `specs/007-application-updates/success-criteria-map.md`, and the `docs/CONTEXT.md` entry.
- [ ] T040 Ravi runs the evals on his key, `application_updates --models fast` and `mikasa --models fast`, and commits the reports. The `application_updates` gates must pass on `fast` before merge (SC-001 with AI).
- [ ] T041 Final review and gates: reviewer agents (Python/FastAPI, security, database, React) over the branch; the full backend suite with the coverage gate (`scripts/check_coverage.py`); all Playwright journeys twice; rebuild the stack; open the PR when Ravi says.

---

## Dependencies & execution order

- **Setup and Foundational**: Setup comes first, then Foundational. T002 blocks everything; T003, T004 and T005 are independent of each other.
- **US1 (T006–T015)**: needs Foundational. T006–T010 run in parallel; T011 needs T007–T010; T012 needs T011; T014 needs T006 and T011.
- **US2 (T016–T022)**: needs US1's T014. T016 and T017 run beside US1.
- **US3 (T023–T028)**: needs T018–T019.
- **US4 (T029–T032)**: needs US2. **US6 (T033–T035)**: needs only T014 and could run beside US2–US4. **US5 (T036–T037)**: needs T019 and T034.
- **Polish**: after the stories Ravi wants in this PR.

## Parallel opportunities

- T003, T004 and T005.
- T006, T007, T008, T009 and T010.
- T013 and T015 beside T012 and T014.
- T016 and T017 beside US1.
- T029 beside US3.
- T039 beside T038.

## Implementation strategy

- **MVP**: Setup, Foundational, US1, US2 and US3. Every application email is found, applied automatically and precisely, with no duplicates and with Undo. This is the main value, at no AI cost for rule-placed emails. Until US6, the scheduled check and the Explore button both run the `all` scope, so they read updates too.
- **Then**: US4 (corrections), US6 (the two buttons), US5 (summary counts).
- Pause after every phase for Ravi's review (memory: stop after each phase).
