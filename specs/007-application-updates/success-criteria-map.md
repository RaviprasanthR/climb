# Success criteria map: Application updates from email (007)

Where each success criterion is checked. Paths are under `backend/` unless noted.

| Criterion | Checked by |
|-----------|------------|
| SC-001 events right, 95% without AI, 98% with | `tests/unit/mail/updates/test_corpus.py` (rules); `tests/unit/evals/test_application_updates_eval.py` and the `application_updates` eval (AI, run by Ravi: T040); `tests/workflow/mail/test_check_updates.py` (whole check) |
| SC-002 precision at least 99% | `tests/unit/mail/updates/test_corpus.py` (no event wrong more than 1 in 100); `tests/workflow/mail/test_multi_email_applications.py` (right job, right event) |
| SC-003 no duplicate job or round, any order | `tests/workflow/mail/test_multi_email_applications.py` (ten applications, five orders, two checks); `tests/workflow/mail/test_same_email_twice.py`; `tests/integration/search/test_updates.py`, `test_updates_rounds.py` |
| SC-004 never backwards, never reopened | `tests/integration/search/test_updates_rank.py`; `test_multi_email_applications.py` |
| SC-005 look-alikes dropped, nothing stored | `tests/unit/mail/updates/test_corpus.py`; `tests/workflow/mail/test_check_updates.py`; the privacy test of T015 |
| SC-006 one site in three layouts | `tests/unit/mail/updates/test_corpus.py` |
| SC-007 Undo restores exactly | `tests/integration/search/test_updates.py`, `test_updates_rounds.py`; `tests/api/mail/test_applications_api.py` |
| SC-008 a correction is applied next time | `tests/workflow/mail/test_corrections_in_check.py`; `tests/api/mail/test_corrections_api.py` |
| SC-009 reflected within one check | `tests/workflow/mail/test_check_applies_updates.py` |
| FR-022, FR-023 the two buttons | `tests/workflow/mail/test_check_scopes.py`; `tests/api/mail/test_checks_api.py`; `frontend/src/features/explore/CheckForUpdates.test.tsx` |
| FR-020 counts | `tests/workflow/mail/test_check_counts.py`; `frontend/src/features/explore/RunSummaryPage.test.tsx` |

**Known limits** (not criteria): the Gmail phrase list never finds about 17% of the corpus (offers, "no longer available", "phone screen", "through to round 3"); a check lists newest first; an email that waited is not re-applied when its job appears later; round `kind` is always `other`.
