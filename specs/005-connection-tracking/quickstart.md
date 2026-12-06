# Quickstart: validating Connection Tracking (005)

Everything below uses synthetic data and the test doubles (fake Gmail with two inbox folders, scripted AI); nothing is sent.

## Prerequisites

- Dev stack: `docker compose -p job-agent up --build -d`, then `GET http://127.0.0.1:8000/api/v1/health` is ok.
- Backend tests: `PYTHONPATH=backend backend/.venv/Scripts/python.exe -m pytest backend/tests -q`.
- E2E: `node frontend/e2e/prepare.mjs`, `docker compose -p hiretitan-e2e -f docker-compose.yml -f docker-compose.e2e.yml up --build -d`, then `npx playwright test` in `frontend/`.
- The acceptance layout is recorded in `research.md` R1 (checked 2026-12-01). For the alert reader fixes (R10), take the masked layouts with `python -m climb.mail_shape --site linkedin` before writing fixtures.

## Scenarios

1. **Record by hand (US1, SC-001)**: on a job in Explore at a company with one contact, press "Record a connection request", pick the contact, save. Expected: Pending on the job page and in In pipeline > Connections; the job is in In pipeline as inquired via connection request; under 30 seconds. Record a second one to a new person: the contact is added to the company. Recording the first again: "already recorded".
2. **Record with Mikasa (US1)**: "I sent a connection request to Priya, engineering manager at Acme, for the backend job". Expected: one confirm, then Pending; Undo removes it.
3. **Acceptance read (US2, SC-002)**: put a synthetic acceptance with Priya's profile link in the fake LinkedIn inbox; run the mail check. Expected: Accepted on the email date; Home shows "Priya accepted your connection request: send your message?"; the fake LLM recorded no call. Run the check again: no change.
4. **Ambiguous and unmatched (US2, SC-003)**: two Pending requests to two contacts named "Priya Sharma" with no profile links, one acceptance for "Priya Sharma". Expected: neither changes; the notice asks which. An acceptance for an unknown person: one notice offering to record it for a job; Dismiss means it never comes back.
5. **Send your message (US2-4)**: open the accepted notice. Expected: Mikasa opens with a LinkedIn message draft for Priya and the job; Mark as sent makes the request Messaged.
6. **Waiting (US3, SC-004)**: move the clock to day 8. Expected: the waiting notice; Keep waiting hides it until day 15; Gave up closes the request. At day 7 exactly, no notice.
7. **LinkedIn alerts (R10)**: synthetic digest and job-suggestion emails in the two real layouts. Expected: one job per card with title, company and place; no AI call.
8. **No sending (SC-007)**: the no-outbound architecture test passes.
