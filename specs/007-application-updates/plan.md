# Implementation Plan: Application updates from email

**Branch**: `007-application-updates` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-application-updates/spec.md`

## Summary

The mail check learns every step of an application, from any sender, and applies it to the right job by itself. (1) A new **updates** scope of the mail check searches Gmail for hiring phrases in the subject or body, plus the known confirmation senders, and never the person's own sent mail. Each email passes a **relevance gate** on its sender, subject and opening lines; anything that is not about the person's own application is dropped with only a count kept. (2) A pure **event reader** places the email as applied, under review, assessment, interview, round cleared, rejected, offer or closed, and takes the company, role, round and interview time from general wording, with no per-site templates. The existing fixed readers still run first for the formats they know. What the rules cannot place goes to the quarantined AI (`read_application_email` v2). (3) A **tracker** applies the event to exactly one matched job: a new outcome field on the job (rejected, offer or closed), interview rounds added or updated in place, never a backward move, and never the same email twice, even across both Gmail accounts. Each change is a reading with a 7-day Undo; anything uncertain waits on Home. (4) The person's **corrections** are remembered by sender and subject shape. (5) **Two buttons**: "Check for updates" on the pipeline page (`/`) (updates only, its own lock, so it runs even while a search runs) and the Explore button (alerts only). The Settings button goes, and the schedule runs both.

Nothing is ever sent. Reused as they are: Gmail reading, the check workflow and its already-read records (002c, 005), confirmations, matching, readings, Undo and the Home notice (004), and interview rounds and the status column (002e).

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5 with React 19 (frontend)

**Primary Dependencies**: FastAPI, SQLAlchemy 2 (async) and Alembic, the LangGraph workflow runner, Pydantic v2, rapidfuzz (already used for title similarity), the standard library `email` and `zoneinfo` for dates; React with TanStack Query, Tailwind theme tokens, Vitest and Testing Library, Playwright. No new dependency.

**Storage**: PostgreSQL 16; new migration `0034_application_updates`

**Testing**: pytest (unit on the pure reader with a synthetic corpus, integration with Testcontainers PostgreSQL, workflow with the fake Gmail and the fake LLM, security, architecture), Vitest, a Playwright journey on the e2e compose; the eval `application_updates` (new) for the AI step

**Target Platform**: self-hosted Docker Compose (API and worker)

**Project Type**: web application (backend + frontend)

**Performance Goals**: no AI call for an email the rules place (SC-001: at least 95% of the corpus); a check of 200 emails ends within the time a check takes today plus the AI calls for the rest; "Check for updates" answers its start request in under 300 ms

**Constraints**: read-only Gmail; never fetch mail without hiring words (clarified); dropped emails leave only a count; the person's own details are cut before storage and AI; no backward move; the same email is applied once across both accounts; no catch-up over older mail (clarified)

**Scale/Scope**: one person; at most 200 emails a check (existing cap, per scope); tens of application emails a week; synthetic corpus of at least 150 application emails from at least 20 hiring systems and 100 look-alikes

## Constitution Check

*GATE: passed before Phase 0; re-checked after Phase 1 (no change).*

| Principle | How this plan complies |
|---|---|
| I. Human in the loop, no outbound actions | Nothing is sent, replied to, accepted or declined, and links in emails are never opened. Updates apply automatically because Ravi asked for it (2026-12-04). The constitution allows a recorded change the person can undo, as 004 did for confirmations: every change is a reading with a 7-day Undo and a Home notice, and anything uncertain waits for the person. |
| II. Truthful profile | Untouched: no profile facts are written. |
| III. Untrusted input is data | Email text is sanitised, delimited and screened (existing path). The gate and the reader are pure functions over the cut text. The AI returns a strict, bounded schema whose values must appear in the email. Instruction-like text is a signal and never followed (edge case). |
| IV. Validated, versioned, provider-agnostic AI | `read_application_email` v2 (`fast`) adds the event, round and interview time. Its schema checks run in code, and the new eval `application_updates` covers it. With no key, the email waits on Home. |
| V. Test-first | Each task starts with tests named after FR and SC ids. The synthetic corpus is the recall and precision test (SC-001..SC-006), with a security test for the cut and for dropped emails. |
| VI. Lean architecture | No new process, service or dependency. Code goes in the existing `mail` and `search` modules, with one new table and a few columns; the check workflow gains a scope rather than a second workflow. |
| VII. Permitted sources only | Only the person's inbox, read-only, through the existing Gmail client; no job site is called. |
| VIII. Self-hosted privacy | The Gmail search is limited to hiring phrases and excludes the person's own mail. Dropped emails are counted, never stored. Readings keep job fields only, and the private-value security test covers the new path. |

No violations.

## Project Structure

### Documentation (this feature)

```text
specs/007-application-updates/
├── plan.md              # this file
├── research.md          # Phase 0 decisions (R1-R12)
├── data-model.md        # Phase 1 tables and columns
├── quickstart.md        # Phase 1 validation guide
├── contracts/
│   ├── rest-api.md      # new and changed endpoints
│   └── actions.md       # Mikasa's mail check action gains a scope
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
backend/src/climb/
├── mail/
│   ├── domain/updates/                 # NEW, pure
│   │   ├── query.py                    #   hiring phrases and the updates Gmail query (R1)
│   │   ├── gate.py                     #   about the person's own application or not (R2)
│   │   ├── events.py                   #   event wording, precedence (R3)
│   │   ├── parts.py                    #   company, role, round number from general wording (R4)
│   │   ├── when.py                     #   interview date, time and zone (R5)
│   │   ├── quoted.py                   #   cut quoted replies and forwarded blocks (R6)
│   │   ├── shape.py                    #   sender + subject shape for corrections (R10)
│   │   ├── key.py                      #   message key for one-email-once (R9)
│   │   └── read.py                     #   composes quoted → cut → gate → events → parts → when
│   ├── domain/confirmations/cut.py     #   more personal-data markers (FR-008)
│   ├── domain/senders.py               #   build_query and its re-check accept the updates query
│   ├── workflow/check.py               #   scope: all | alerts | updates; unknown senders in updates
│   ├── workflow/ai_read.py             #   v2 answer: event, round, interview time
│   ├── application/ports.py            #   CheckRuns.start(scope=...)
│   ├── api/checks.py                   #   POST /mail/checks {scope}
│   ├── api/applications.py             #   readings list and notice gain events; correct; dismiss
│   ├── api/corrections.py              #   NEW: list and remove remembered corrections
│   └── infra/models.py, repos.py       #   readings columns; mail_corrections; checks scope
├── search/
│   ├── application/applications.py     #   record_application stays for "applied"
│   ├── application/updates.py          #   NEW: apply an event to one job, undo (R7-R9)
│   ├── infra/updates_store.py          #   NEW: SQL adapter for the tracker's store port
│   ├── domain/interviews.py            #   status_summary shows the outcome first
│   └── infra/models.py                 #   jobs.outcome, outcome_on
├── mail_wiring.py                      #   updates-scope lock; wiring of the tracker
├── actions/risky_jobs.py               #   start_mail_check gains scope
├── actions/job_changes.py              #   set_outcome, clear_outcome
└── prompts/read_application_email/v2/
backend/evals/application_updates/      # NEW eval for the AI step (SC-001 with AI)
backend/tests/fixtures/application_emails/  # NEW synthetic corpus (SC-001..SC-006)
backend/alembic/versions/0034_application_updates.py

frontend/src/
├── features/home/                      # the updates notice with Undo, "Not a job email", pick the
│                                       #   event, and the waiting list (link to a job or dismiss)
├── features/explore/                   # the check button starts the alerts scope
├── features/settings/                  # Gmail: no check button; remembered corrections list
├── features/explore/PipelinePage.tsx  # the pipeline (route /): "Check for updates", outcome in the status column
└── features/jobs/                      # job page: outcome control and the email history
```

**Structure Decision**: the existing web-application layout and module boundaries. `mail` reaches `search` only through its application ports, as confirmations already do, so the import-linter contracts stay as they are. The pure reader lives in `mail/domain/updates/` beside `confirmations/`; applying an event to a job is a `search` use case, as `record_application` is.

## Complexity Tracking

None.
