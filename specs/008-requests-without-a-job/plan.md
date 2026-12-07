# Implementation Plan: Connection Requests Without a Listed Job

**Branch**: `008-requests-without-a-job` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/008-requests-without-a-job/spec.md`

## Summary

A connection request gets a **reason**: a listed job (today's behaviour), a LinkedIn post, or a job posting outside the list. The same `connection_requests` table, the same state machine, the same matching of acceptance emails and the same Home notices serve all three, so there is one code path to keep correct. (1) **Data**: migration `0037` adds a `reason` and the fields a post or posting needs, and makes `job_id` and `outreach_record_id` optional, with check constraints that tie each reason to its fields. (2) **Recording**: a request without a job is created directly (no outreach record, no job, no company, no contact) from the Connections tab or by Mikasa; its Undo removes it. (3) **Acceptances**: the email reader and matcher are unchanged; the candidate list now includes requests without a job, and an unmatched acceptance can be recorded for any reason. (4) **Message**: the "send your message?" notice opens Mikasa with a prepared turn built from the recorded details; the person marks the message sent with a status action, since there is no job draft to mark. (5) **Lists and notices** say what each request was for. (6) A request can be attached to a listed job later, with Undo.

Nothing is ever sent. No new prompt, no new process, no new dependency.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5 with React 19 (frontend)

**Primary Dependencies**: FastAPI, SQLAlchemy 2 (async) and Alembic, Pydantic v2; React with TanStack Query, Tailwind theme tokens, Vitest and Testing Library, Playwright. No new dependency.

**Storage**: PostgreSQL 16 (one schema); new migration `0037_requests_without_a_job` altering `connection_requests` only

**Testing**: pytest (unit, integration against a real PostgreSQL, API, workflow with the fake Gmail and the fake LLM, security), Vitest, a Playwright journey on the e2e compose project `climb-e2e`; the `mikasa` eval gains cases for the new actions

**Target Platform**: self-hosted Docker Compose (API and worker) on the person's machine

**Project Type**: web application (backend + frontend)

**Performance Goals**: recording answers in under 300 ms; the Connections list and Home notices load in one request each; no AI call to read an acceptance

**Constraints**: no sending of any kind (the no-send scanner still passes); links are validated and never opened or fetched; free text is length-limited, stored as plain text and shown escaped; contact and recipient names are never returned to the AI (002b FR-022)

**Scale/Scope**: one person; tens of requests a month

## Constitution Check

*GATE: passed before Phase 0; re-checked after Phase 1 (no change).*

| Principle | How this plan complies |
|---|---|
| I. Human in the loop, no outbound actions | Nothing is sent. Recording, attaching and status changes only state what the person did, each with a 7-day Undo. The message is written in the chat for the person to send themselves. |
| II. Truthful profile | The message Mikasa writes for a request without a job rests on the confirmed profile and the few recorded details; her reply goes through the existing reply check that rejects claims not backed by the profile. The post or posting text is never fetched. |
| III. Untrusted input is data | Names, links, titles, companies and notes typed or pasted by the person are length-limited and stored as plain text. They reach the AI only inside delimited tool results, as other tool data does, and never as instructions; the person's own typed or pasted text is not screened for injection signals (it is their own words, sanitized and length-limited, and no AI step reads it on its own); the prepared Mikasa turn names the request (person, date, reason) but holds neither the note nor a link; Mikasa reads the note through `list_connections`, inside a delimited tool result, so pasted text is never taken as the person's request and nothing can be fetched (changed 2026-12-07: a pasted hiring post in the note made the topic check refuse the turn). Links are never opened. The acceptance email is read by the existing fixed reader. |
| IV. Validated, versioned, provider-agnostic AI | No new prompt and no AI in reading or matching. The new Mikasa actions are typed and validated like the 005 ones; the `mikasa` eval gains cases, and a prompt version is added only if those cases fail without it. |
| V. Test-first | Each task starts with tests named after FR/SC ids. The reason rules are a pure function with unit tests; persistence, matching and Undo have real-database tests; the migration has an up and a down test. |
| VI. Lean architecture | No new process, service, port or dependency. One table is extended rather than a second one added, so statuses, notices and matching stay in one place. A new pure module `connections/domain/reasons.py` holds the field rules. |
| VII. Permitted sources only | Nothing new is read or fetched. The only input is what the person types and the acceptance emails already read. |
| VIII. Self-hosted privacy | Names, links and notes stay in the local database. "Delete all my data" removes requests without a job with everything else. Fixtures are synthetic. |

No violations.

## Project Structure

### Documentation (this feature)

```text
specs/008-requests-without-a-job/
├── plan.md              # this file
├── research.md          # Phase 0 decisions (R1-R9)
├── data-model.md        # Phase 1 table changes
├── quickstart.md        # Phase 1 validation guide
├── contracts/
│   ├── rest-api.md      # new and changed endpoints
│   └── actions.md       # new and changed Mikasa actions
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
backend/src/climb/
├── connections/
│   ├── domain/reasons.py              # NEW, pure: required fields per reason, link and length checks, keys (FR-001..005)
│   ├── domain/matching.py             # candidate link now covers a request's own profile link (FR-010)
│   ├── application/requests.py        # record_outside_request, attach_to_job, undo of a recording (FR-007, FR-008, FR-017)
│   ├── application/acceptances.py     # unchanged rules; candidates include requests without a job
│   ├── application/notices.py         # record an unmatched acceptance for any reason (FR-011)
│   ├── infra/models.py, repos.py      # reason, source fields, keys, optional job and record
│   └── api/connections.py             # contracts/rest-api.md
├── connections_wiring.py              # views with outer joins; candidates; save the profile link on the request
├── actions/connections.py             # record_outside_connection_request, set_connection_status gains "messaged", list_connections (contracts/actions.md)
└── assistant/                         # read tool registration only
backend/alembic/versions/0037_requests_without_a_job.py
backend/evals/mikasa/cases.py          # new action cases (SC-001)

frontend/src/
├── features/explore/ConnectionsTab.tsx            # "For" column, kind filter, Record button, Attach (FR-015, FR-017)
├── features/jobs/RecordOutsideRequestDialog.tsx   # NEW: reason, link, title, company, name, note (US1, US2)
├── features/jobs/connectionsApi.ts                # new calls and types
├── features/jobs/forLabel.ts                      # NEW: one helper for "what it was for" (list, notices, prepared turn)
├── features/home/ConnectionNotices.tsx            # "for" text, Record-it for any reason, prepared message turn (FR-011, FR-012, FR-013)
└── features/jobs/ConnectionActions.tsx            # "I sent the message" for a request without a job
docs/user-guide/connection-tracking.md             # the three reasons, attaching, message flow
docs/architecture.md                               # one paragraph: reasons on connection requests
specs/005-connection-tracking/spec.md              # mark FR-002 and one edge case as superseded by 008 (done at the end)
```

**Structure Decision**: no new module. 005's `connections` module (domain, application, infra, api) takes the change, with one new pure file for the reason rules. The composition roots `connections_wiring.py` and `drafts_wiring.py` stay where they are; `drafts_wiring.py` is touched only so a LinkedIn message recorded on a job never tries to message a request without a job.

## Complexity Tracking

None.
