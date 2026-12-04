# Quickstart: validating Application updates from email (007)

Everything below uses synthetic data and the test doubles: no real mail, no real AI, nothing sent.

## Prerequisites

- **Dev stack**: `docker compose -p job-agent up --build -d`, then check that `GET http://127.0.0.1:8000/api/v1/health` is ok.
- **Backend tests**: `cd backend && uv run --frozen pytest -q`.
- **Corpus score**: `cd backend && uv run --frozen pytest -q tests/unit/mail/updates/test_corpus.py`. It prints recall and precision per event and per hiring system.
- **E2E**: on the isolated project `hiretitan-e2e`, never against dev. Run `node frontend/e2e/prepare.mjs`, bring up the e2e compose with the port override, then run `npx playwright test` in `frontend/`.

## Scenarios

Until the two buttons exist (US6, T035), "Check for updates" below means the Explore button or the schedule, which run the `all` scope.

1. **Any sender (US1, SC-001, SC-006)**: put the synthetic corpus in the fake Gmail folder, then press "Check for updates" on the pipeline page (Home, `/`).
   - Expected: at least 95% of application emails read with the right event and no AI call.
   - The same site in three layouts all read.
   - The summary shows found, applied, waiting and dropped counts.
2. **Look-alikes (FR-002, SC-005)**: loan, visa and admission emails, interview-tips newsletters and job alerts.
   - Expected: at least 99% dropped.
   - No subject, sender or text of a dropped email in any table (security test scans the database) and none in any AI request.
3. **Automatic updates (US2)**: give jobs at applied, with a round, and with an outcome. Then add a rejection, an interview invitation for "12 December at 15:00 IST", a next-round email, an offer and a closed email.
   - Expected: the outcome is rejected and the round failed; a technical round is added at 15:00 IST; the open round is cleared and the next one added; the outcome is offer; the outcome is closed.
   - Home lists each change with Undo.
4. **Undo (FR-013, SC-007)**: undo each change.
   - Expected: each job equals its state before.
   - After editing a job by hand, Undo answers "changed since".
   - After 7 days (clock moved), Undo answers "too late".
5. **No duplicates (US3, SC-003, SC-004)**: for one application, add a LinkedIn confirmation, a Greenhouse confirmation, a received reminder, an interview, a reschedule and the same rejection twice. Read them shuffled over two checks, and the rejection also from the LinkedIn account.
   - Expected: one job, one round at the rescheduled time, and the outcome rejected once.
   - An older "received" email does not move the job back.
6. **Waiting (FR-010, Q5)**:
   - Two openings at one company and an interview email: it waits with both jobs listed. Linking one applies it.
   - A recruiter's cold "we'd like to interview you": it waits with "no matching job". Dismiss removes it.
7. **Corrections (US4, SC-008)**:
   - Mark a reading "Not a job email". The next email of that shape from that sender is dropped.
   - Relabel an "under review" as "rejected". The next one of that shape is applied as rejected.
   - Remove the correction in Settings, and the normal reading returns.
8. **Two buttons (US6)**:
   - "Check for updates" while a search runs: it starts, applies updates only, and Explore gets no jobs.
   - The Explore button: alerts only, and no job outcome changes.
   - A second press of a running button shows the running check.
   - Settings → Gmail has no check button.
9. **AI step (FR-007, R11)**: emails the rules cannot place, with the scripted AI answering one event, then `unsure`.
   - Expected: the first is applied, and the second waits with "not sure".
   - With no key, both wait.
   - Real model: `cd backend && uv run --frozen python -m evals.run application_updates --models fast --yes`.
