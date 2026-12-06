# Success criteria map (005-connection-tracking)

| SC | What proves it |
|---|---|
| SC-001 | `tests/workflow/assistant/test_record_connection_action.py` (at most two answers to Mikasa); `frontend/e2e/connections.spec.ts` (US1 journey); T035 manual timed recording under 30 seconds (Ravi) |
| SC-002 | `tests/unit/mail/test_acceptance_reader.py`; `tests/integration/connections/test_acceptances.py`; `tests/workflow/mail/test_check_acceptances.py::test_SC002_an_acceptance_marks_the_request_accepted_with_no_ai` |
| SC-003 | `tests/integration/connections/test_acceptances.py` (two or more matches change nothing and ask); `test_check_acceptances.py::test_SC003_the_same_email_is_never_read_twice` |
| SC-004 | `tests/unit/connections/test_status.py::test_SC004_waiting_boundaries`; `tests/integration/connections/test_reminders.py::test_SC004_waiting_shows_after_more_than_seven_days_only` |
| SC-007 | `tests/architecture/test_no_send.py::test_005_the_connections_package_is_scanned_and_sends_and_fetches_nothing` and the existing no-outbound scans; `tests/security/connections/test_no_tokens_leak.py` (no token in the database, logs, API answers or anything the AI can read) |
| SC-008 | `tests/integration/connections/test_status_changes.py::test_SC008_undo_restores_the_status_before_the_change`; `tests/api/connections/test_status_api.py::test_SC008_undo_and_its_refusals` |

Nothing in this feature sends anything. The fixtures (emails, addresses, tokens) are synthetic.
