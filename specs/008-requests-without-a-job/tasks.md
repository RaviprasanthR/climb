---
description: "Task list for 008-requests-without-a-job"
---

# Tasks: Connection requests without a listed job

**Input**: Design documents from `specs/008-requests-without-a-job/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/actions.md](contracts/actions.md), [quickstart.md](quickstart.md).

**Tests**: **Mandatory** (constitution V). Every test name carries the FR, SC, US or EC id it verifies. Every task is one red → green → refactor cycle and **one commit**, made when Ravi says so, with the commit skill. All fixtures are synthetic (Priya Rao, Sam Lee, Acme, Globex), never real people.

**Organization**:
- Setup, then Foundational (migration, models, the pure reason rules, views with optional job).
- US1 (post), US2 (posting), US3 (acceptance says what it was for, message flow). These three P1 stories make the MVP.
- Then US4 (one list, filters, reminders), US5 (unmatched acceptance for any reason), US6 (attach to a job), Polish.
- Implementation pauses for Ravi's review at the end of every phase.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US6 from spec.md; Setup, Foundational and Polish tasks have no story label
- Paths: `connections/…`, `actions/…` = `backend/src/climb/…`; tests under `backend/tests/…`; frontend under `frontend/src/…`
- Frontend: format new code with `--no-semi --single-quote --print-width 100`; never run plain `prettier --write` on existing files. After an API change run `npm run gen:api` in `frontend/` and commit `backend/openapi.json` and `frontend/src/api/schema.d.ts` with the task.
- The no-send scanner bans `.delete()`/`.post()`/`.put()`/`.patch()` method-call names in scanned packages; name repo methods `remove`, `clear_*`, `set_*`, `save`.
- After each phase rebuild the dev stack: `docker compose -p job-agent up --build -d`, then wait for `/api/v1/health`. Playwright runs only on the isolated `climb-e2e` project, never against dev.

---

## Phase 1: Setup

- [X] T001 Record the baseline on `008-requests-without-a-job`: backend suite, ruff, ruff format, mypy --strict, lint-imports, frontend tests, eslint and build all green. Note the counts in `docs/CONTEXT.md`.

---

## Phase 2: Foundational (blocking prerequisites)

- [X] T002 Write the migration `backend/alembic/versions/0037_requests_without_a_job.py` and update the `ConnectionRequestRow` model in `connections/infra/models.py`, exactly as in data-model.md:
  - New columns: `reason` (text, NOT NULL, default `job`), `recipient_role` (≤ 120), `recipient_profile_link`, `source_link` (≤ 2000), `source_title` (≤ 200), `source_company` (≤ 120), `note` (≤ 500), `recipient_key`, `source_key`, `recording_undo_until` (timestamptz). `contact_name` keeps its limit of 200.
  - `job_id` and `outreach_record_id` become NULLABLE (the `outreach_record_id` unique constraint stays).
  - Constraints: `reason_values`, `job_iff_listed`, `outside_has_link`, `posting_has_title_company`, `listed_has_no_source`, and a length check on each new text column.
  - Indexes: `uq_connection_requests_open_outside` on (`recipient_key`, `source_key`) where `reason <> 'job'` and status is Pending or Accepted; `ix_connection_requests_reason`. The 005 indexes stay.
  - Downgrade: delete rows whose reason is not `job`, drop the new indexes, constraints and columns, restore the NOT NULLs (as `0034`).

  Tests first: `tests/integration/platform/test_migration_0037.py` (FR-018: old rows become `job` on upgrade; each constraint rejects a half-filled row; downgrade removes outside rows and keeps listed ones).
- [X] T003 [P] Write the pure reason rules `connections/domain/reasons.py` (FR-001, FR-002, FR-004, FR-006): `post` needs link and name; `posting` needs link, title, company and name; a link must be `http` or `https` with a host and at most 2000 characters and is never opened; names, titles, companies, roles and notes are trimmed, control characters removed, length-limited as in data-model.md, empty counts as missing; `sent_on` not in the future; returns `recipient_key` (`name_key`) and `source_key` (`link_key`). Errors: `missing_field` (names the field), `invalid_link`, `too_long` (names the field), `date_in_future`. Tests: `tests/unit/connections/test_reasons.py` (FR-001, FR-002, FR-004, FR-006, EC link, EC injection text stored as plain text).
- [X] T004 Make the views and repos accept a request without a job (research R8): `ConnectionView` gains `reason`, `source_link`, `source_title`, `source_company`, `recipient_role`, `recipient_profile_link`, `note`; `job_id`, `job_title`, `company` and `outreach_record_id` become optional; the list query in `connections/infra/repos.py` and `connections_wiring.py` uses outer joins to job, contact and outreach record and hides a request only when its job is deleted; the Undo time shown is `undo_until`, else `recording_undo_until`, else the outreach record's. Tests: `tests/integration/connections/test_views_outside.py` (FR-015, FR-016: a request without a job is listed and never appears on a job page; FR-018, SC-009: listed-job views unchanged).

**Checkpoint**: migration applies and rolls back, the reason rules are pure and tested, views read a request without a job. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 3: User Story 1 — Record a request sent because of a LinkedIn post (P1) 🎯 MVP

**Goal**: record a request for a post from the Connections tab or by telling Mikasa; no job, company or contact is created.

**Independent test**: with no jobs, record a request for a post; it shows Pending with the link, name and note; Undo removes it.

- [X] T005 [P] [US1] Tests for recording (red): `tests/integration/connections/test_record_outside.py` (US1 AS1–AS4, AS6, FR-003, FR-005, FR-006, SC-006: Pending request dated today or the given date; role, company, profile link and note kept; no job, company, contact or pipeline row created or changed; the same person and post twice is `already_recorded` while Pending or Accepted and allowed after Gave up; Undo within `recording_undo_until` removes it, after the window `undo_expired`; constitution VIII: "Delete all my data" (`SqlDeleteAllStore` in `setup_wiring.py`) removes requests without a job along with everything else) and `tests/api/connections/test_post_connections.py` (contracts/rest-api.md `POST /connections` and the changed undo: `201`, `422 missing_field`, `422 invalid_link`, `422 too_long`, `422 date_in_future`, `409 already_recorded` carrying the existing id, undo `204`).
- [X] T006 [US1] Implement `record_outside_request` and the recording Undo in `connections/application/requests.py` (uses `reasons.py`; writes `recording_undo_until` = now + 7 days; saves nothing in jobs, companies or contacts), the repo methods in `connections/infra/repos.py`, and `POST /connections` plus the changed `POST /connections/{id}/undo` in `connections/api/connections.py` with the new `ConnectionOut` shape (`reason`, `job` or `source`, `contact` null, `contact_name` always the recipient). Run `npm run gen:api`.
- [X] T007 [P] [US1] Tests for the dialog (red): `frontend/src/features/jobs/RecordOutsideRequestDialog.test.tsx` (US1 AS1, AS2, SC-001: reason picker, link, name, optional role, company, profile link, note, date defaulting to today; the date cannot be in the future; refusal messages say what is missing; "already recorded" shows the existing request).
- [X] T008 [US1] Build `RecordOutsideRequestDialog.tsx` (reason `A LinkedIn post` first; the posting fields appear for the second reason, in T012), the new calls and types in `connectionsApi.ts`, and a "Record a connection request" button in `features/explore/ConnectionsTab.tsx`, with the 7-day Undo toast as in 005.
- [X] T009 [P] [US1] Tests for the Mikasa action (red): `tests/unit/actions/test_record_outside_connection_request.py` (US1 AS5, FR-007: flat args validated by `reasons.py`; staged and confirmed like the 004 and 005 actions; a change record with Undo that removes the request; never records against a listed job) and a `tests/security/` case that the recipient's name is never returned by a read tool (002b FR-022).
- [X] T010 [US1] Implement `record_outside_connection_request` in `actions/connections.py` and register it (and its Undo) in `workflow_registry`; add the line to Mikasa's tool list in the assistant package without a new prompt (research R7). Tests from T009 pass.

**Checkpoint**: US1 works alone from the tab and from chat. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 4: User Story 2 — Record a request for a job posting outside the list (P1)

**Goal**: the second reason, with title and company required.

**Independent test**: record a request for a posting with link, title, company and name; it is listed as "<title> at <company>"; Explore and the pipeline are unchanged.

- [X] T011 [P] [US2] Tests (red): extend `tests/integration/connections/test_record_outside.py` and `tests/api/connections/test_post_connections.py` (US2 AS1, AS2, AS3, SC-006: posting needs link, title, company and name, each missing one refused naming the field; nothing linked to a job added later; the same person and posting link twice is `already_recorded`).
- [X] T012 [US2] Show the title, company and link fields for the second reason in `RecordOutsideRequestDialog.tsx` and extend `RecordOutsideRequestDialog.test.tsx` (US2 AS1, AS2).
- [X] T013 [P] [US2] Extend `tests/unit/actions/test_record_outside_connection_request.py` (US2 AS4: for `posting` the title and company are required; a pasted job link without them makes the action ask) and make T010's action pass.

**Checkpoint**: both outside reasons record. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 5: User Story 3 — An acceptance is noticed and says what it was for (P1)

**Goal**: acceptance emails match a request without a job; the Home notice says what it was for; opening it starts Mikasa with a prepared turn; marking the message sent makes the request Messaged.

**Independent test**: Pending request for a post plus a synthetic acceptance email for the same profile; a mail check makes it Accepted, Home names the post, and the notice opens Mikasa with the prepared turn. No AI reads the email.

- [X] T014 [P] [US3] Tests for matching (red): `tests/unit/connections/test_matching_outside.py` and `tests/workflow/test_acceptance_outside.py` (US3 AS1, AS2, AS3, AS6, FR-010, SC-002, SC-003: the matcher is unchanged; a candidate's profile link is its contact's link or, with no contact, its own `recipient_profile_link`; exact name match only when the request has no link; one match is Accepted on the email's date; two or more change nothing and the notice names what each was for; a profile link learned from a unique name match is saved on the contact if there is one, else on the request; the same email read twice changes nothing; zero AI calls).
- [X] T015 [US3] Update `connections/domain/matching.py`, `connections/application/acceptances.py` and `connections_wiring.py` (candidates include requests without a job; save the profile link on the request when there is no contact; Undo returns the request to Pending, US3 AS7). Tests from T014 pass.
- [X] T016 [P] [US3] Tests for the status action (red): `tests/integration/connections/test_status_messaged.py`, `tests/api/connections/test_status_messaged.py` and `tests/unit/actions/test_set_connection_status.py` (US3 AS5, FR-009, EC "Mark as sent": `messaged` allowed for an Accepted request without a job; for a listed-job request `409 use_recorded_message` and Mikasa's `use_recorded_message`; a request recorded after its acceptance email was read can be marked Accepted by hand (EC); Undo restores the previous status; the response carries a new Undo time; `drafts_wiring.py` never tries to move a request without a job when a LinkedIn message is recorded on a job).
- [X] T017 [US3] FR-009 is read for a request without a job as: Messaged is reached by this status action, since no recorded message exists (research R6). Allow `messaged` in `connections/application/requests.py`, `connections/api/connections.py` and `actions/connections.py` (`set_connection_status`), and touch `drafts_wiring.py` only for the guard above. Run `npm run gen:api`.
- [X] T018 [P] [US3] Tests for the notices (red): `frontend/src/features/home/ConnectionNotices.test.tsx` and a new `frontend/src/features/jobs/forLabel.test.ts` (US3 AS3, AS4, FR-012, SC-004: one helper builds the "for" text — the job's title and company, "Post by <name>", "<title> at <company>" — used by the list, the notices and the prepared turn; the "send your message?" notice for a request without a job opens Mikasa with the prepared turn from contracts/actions.md; the choose-one question names each candidate's reason; a listed-job notice is unchanged).
- [X] T019 [US3] Add `frontend/src/features/jobs/forLabel.ts`; update `ConnectionNotices.tsx` (the "for" text; the prepared turn built from the recorded details only, sent through the existing `prepareMikasa` event in `features/assistant/prepared.ts` by extending `messageRequest` in `connectionsApi.ts` for a request without a job (the "Write the message" buttons already call it for listed-job requests) — name, reason, post or posting title and company, note — never the link's content, FR-013) and `ConnectionActions.tsx` ("I sent the message" for a request without a job calls the `messaged` status). Tests from T018 pass.
- [X] T020 [US3] Add `tests/security/test_outside_untrusted.py` (EC injection, constitution III, FR-004): notes, titles, companies and names that look like instructions are stored as plain text, shown escaped, reach the prepared turn only as a quoted note (no link in it) because typed text is exempt from screening (plan, Constitution III), and no link is ever opened or fetched; and extend the no-send architecture test to cover the new modules (FR-014, SC-007).

**Checkpoint**: the P1 MVP works end to end. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 6: User Story 4 — One list, filters and reminders for all kinds (P2)

**Goal**: the Connections tab shows all kinds with "for", filters by kind; the 7-day waiting notice and the second "send your message?" notice work for every reason.

**Independent test**: one request of each kind in each status lists correctly; filtering narrows it; 8 days after recording a request without a job the waiting notice shows with its "for" text.

- [X] T021 [P] [US4] Tests (red): `tests/api/connections/test_list_kind.py` (`GET /connections?kind=` and `status=`, newest first, FR-015), `tests/workflow/test_reminders_outside.py` (US4 AS3, AS5, FR-012, SC-005: Pending more than 7 days shows the waiting notice whatever the reason and none at 7 days or fewer; Accepted more than 7 days with no message asks once more; Keep waiting, Accepted and Gave up work; fake clock) and `tests/integration/connections/test_regression_005.py` (SC-009: the 005 listed-job scenarios still pass unchanged).
- [X] T022 [US4] Implement the `kind` filter in the repo and `GET /connections`; make the reminder queries in `connections/application/notices.py` read requests without a job (they have no job to join). Run `npm run gen:api`. Also return a full `ConnectionOut` for each notice's connection and each acceptance candidate (contracts/rest-api.md `GET /connections/notices`), tested in `tests/api/connections/test_list_kind.py`.
- [X] T023 [P] [US4] Tests (red): `frontend/src/features/explore/ConnectionsTab.test.tsx` (US4 AS1, AS2, AS4: the "For" column with a link where there is one, the kind filter next to the status filter, newest first; a listed-job row looks as in 005).
- [X] T024 [US4] Update `ConnectionsTab.tsx` (the "For" column through `forLabel.ts`, the kind filter) and `ConnectionNotices.tsx` for the waiting notice text.
- [X] T025 [P] [US4] Tests (red): `tests/unit/actions/test_list_connections.py` and a security case (contracts/actions.md `list_connections`: filters by status and kind; returns ref, reason, status, dates and, for a post or posting, link, title and company; for a listed job the job ref; never the recipient's name, 002b FR-022; `get_job` still lists only that job's requests).
- [X] T026 [US4] Implement the read tool `list_connections` in `actions/connections.py` and register it with the assistant's read tools.

**Checkpoint**: one list, all reminders. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 7: User Story 5 — An unmatched acceptance can be recorded for any reason (P2)

**Goal**: one notice for an unmatched acceptance offering a listed job, a post or a posting, or dismissal.

**Independent test**: a synthetic acceptance matching no request makes one notice; recording it for a post gives an Accepted request with the post reason; dismissing hides it for good.

- [X] T027 [P] [US5] Tests (red): `tests/integration/connections/test_resolve_outside.py` and `tests/api/connections/test_resolve_outside.py` (US5 AS1–AS3, FR-011: `outside` body with `reason`, link, title, company, role, note; name and profile link taken from the email; created as Accepted on the email's date and linked to the acceptance; exactly one of `connection_id`, `job_ref` or `outside` else `422 one_of_required`; the errors of `POST /connections`; dismiss is never offered again; Undo removes it).
- [X] T028 [US5] Implement the `outside` branch of `POST /connections/acceptances/{acceptance_id}/resolve` in `connections/application/notices.py` and `connections/api/connections.py`; rename the error to `one_of_required`. Run `npm run gen:api`.
- [X] T029 [P] [US5] Tests (red): `frontend/src/features/home/ConnectionNotices.test.tsx` (US5 AS1, AS2: the unmatched notice offers the three reasons with name and link filled in, or dismiss).
- [X] T030 [US5] Update `ConnectionNotices.tsx` to reuse `RecordOutsideRequestDialog.tsx` in a "from an acceptance" mode (name and profile link read-only).

**Checkpoint**: no acceptance is left without a way to record it. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 8: User Story 6 — Attach a request to a listed job later (P3)

**Goal**: attach a post or posting request to a job; Undo returns it.

**Independent test**: record a posting request, add a job, attach it; it shows on the job page; Undo returns it to a posting request.

- [X] T031 [P] [US6] Tests (red): `tests/integration/connections/test_attach.py` and `tests/api/connections/test_attach.py` (US6 AS1–AS3, FR-017, research R9: reason becomes `job` and `job_id` is set; source fields kept in `previous.attached`; the job is marked inquired via connection request when not in the pipeline (005 FR-004); `409 already_recorded` when the job already has an open request to that person; `409 not_outside`; `404 not_found`; the request shows on the job page; Undo within 7 days restores reason and fields; the sent date, status and acceptance link are kept).
- [X] T032 [US6] Implement `attach_to_job` in `connections/application/requests.py`, its Undo, and `POST /connections/{id}/attach`. Run `npm run gen:api`.
- [X] T033 [P] [US6] Tests (red): `frontend/src/features/explore/ConnectionsTab.test.tsx` ("Attach to a job" on a post or posting row only, with a job picker and an Undo toast).
- [X] T034 [US6] Add the "Attach to a job" action to `ConnectionsTab.tsx`.

**Checkpoint**: all six stories work. Rebuild dev stack. Stop for Ravi's review.

---

## Phase 9: Polish and cross-cutting

- [X] T035 [P] Add the cases to `backend/evals/mikasa/cases.py` (contracts/actions.md, SC-001): record a post with link and name; record a posting with title and company in the message; link missing (she asks, does not guess); mark a message sent; "the Backend Engineer job at Acme" still goes to `record_connection_request`. Run `PYTHONPATH=backend python -m evals.run mikasa --models fast --yes`; the existing bars hold (at least 90% right action, 0 risky changes without a card). Add a prompt version only if these cases fail.
- [X] T036 [P] Update `docs/user-guide/connection-tracking.md` (the three reasons, attaching, the message flow) and `docs/architecture.md` (one paragraph on reasons); in `specs/005-connection-tracking/spec.md` mark FR-002 and the edge-case line "Nothing is recorded without a job" as superseded by 008.
- [X] T037 Playwright journey on the isolated `climb-e2e` stack (quickstart scenarios 1–8: post, posting, acceptance and prepared turn, two matches, filters, unmatched, attach, Mikasa). Check the e2e API port first; never run it against dev on `:8000`.
- [X] T038 Run the gates: backend suite, ruff, ruff format, mypy --strict, lint-imports, pip-audit, frontend tests, eslint, tsc, build, the no-send scanner, and the `0037` up and down tests. Update `docs/CONTEXT.md` (project facts only) and confirm quickstart.md against the running stack.

---

## Dependencies and order

- Phase 1 → Phase 2 → everything else. Phase 2 blocks all stories.
- US1 and US2 share `RecordOutsideRequestDialog.tsx` and the recording code; US2 follows US1 in the same files (T011–T013 after T005–T010).
- US3 needs US1 (a request to match). US4, US5 and US6 each need only Phases 2 and 3; US5 reuses the dialog from US1/US2; US4's `forLabel.ts` comes from T019.
- Within a story: tests, then implementation, then API regeneration, then frontend.

## Parallel examples

- Phase 2: T003 alongside the model work of T002.
- US1: T005, T007 and T009 are all test-only and independent.
- US3: T014, T016 and T018 are independent test tasks.
- After Phase 5: US4, US5 and US6 can proceed in any order.

## Implementation strategy

- **MVP**: Phases 1–5 (US1, US2, US3): a request can be recorded for a post or a posting, its acceptance is matched, the notice says what it was for, and the message flow ends in Messaged.
- Then US4, US5, US6 in priority order, each shippable on its own; Polish last.
- Pause after every phase for Ravi's review. No implementation starts until Ravi has approved the spec, plan and tasks and says to start.
