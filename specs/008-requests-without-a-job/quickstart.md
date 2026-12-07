# Quickstart: Connection Requests Without a Listed Job

How to check the feature end to end once it is built. Names the scenarios in [spec.md](spec.md); the contracts are in [contracts/](contracts/).

## Prerequisites

- The dev stack on `:8000` rebuilt with migration `0037` (`docker compose up -d --build`).
- For journeys: the isolated e2e stack, never the dev stack (the journeys call delete-all):
  `node frontend/e2e/prepare.mjs`, then `docker compose -p climb-e2e -f docker-compose.yml -f docker-compose.e2e.yml up --build -d` with the e2e port override, then `npx playwright test` in `frontend/` with `E2E_BASE_URL` set to the e2e address.
- The fake mailbox is filled with synthetic acceptance emails by the journey. No real email is committed.

## Scenarios

1. **Post (US1)**: open In pipeline, then Connections, press "Record a connection request", pick "A LinkedIn post", enter a link and a name. The request is listed Pending with "Post by <name>" and the link. No job appears in Explore or In pipeline. Undo removes it.
2. **Posting (US2)**: the same with "A job posting": link, title, company, name. The row says "<title> at <company>". Leaving the company out is refused.
3. **Acceptance (US3)**: add a synthetic acceptance email for the same profile (or the same name) to the fake mailbox and run a mail check. The request becomes Accepted; Home shows a notice that names the post or posting; opening it starts Mikasa with the prepared turn; telling her "I sent it" marks the request Messaged.
4. **Two matches (US3 AS3)**: record the same person for a listed job and for a post, then add the acceptance. Nothing changes and the notice asks which one, naming each.
5. **Filters and reminders (US4)**: with one request of each kind, filter the tab by kind and by status. Move the clock 8 days (the API test does this with the fake clock) and see the waiting notice with its "for" text.
6. **Unmatched acceptance (US5)**: an acceptance for someone never recorded shows one notice; record it for a post, or dismiss it.
7. **Attach (US6)**: record a posting request, add a job, attach the request to it. It shows on the job page; Undo returns it to the posting.
8. **Mikasa**: tell her "I sent Priya Rao a request because of her hiring post <link>" and see one recorded request with an Undo; "I sent Sam Lee a request for this posting <link>, Backend Engineer at Globex" does the same.

## Automated checks

- Backend: `pytest` for the new tests (names carry the FR and SC ids), including `0037` up and down, the matching with a request that has only its own profile link, and the no-send architecture test.
- Frontend: Vitest for the dialog, the list and the notices; Playwright for the journey above.
- Eval: `PYTHONPATH=backend python -m evals.run mikasa --models fast --yes` with the new cases; the existing bars still hold.
- Regression: every 005 listed-job test passes unchanged (SC-009).
