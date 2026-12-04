# Application emails (synthetic corpus, feature 007)

The test set for reading every kind of application email by its wording and not by its sender
(SC-001 .. SC-006, FR-014 .. FR-017). **Everything here is invented**: Jane Doe is the only person,
companies are fictional, addresses end in `example.invalid`, and the hiring-system senders use the
public hostname of the system with a generic local part (`no-reply`, `donotreply`). No real email
is, or may ever be, committed (constitution VIII).

## Layout

| Folder | What | Count |
|---|---|---|
| `applications/` | One email about the person's own application, one YAML file each | 195 |
| `lookalikes/` | Emails that use hiring words but are not about one (loans, visas, admissions, rentals, newsletters, orders, promotions...), and job alerts | 113 |
| `multi/` | Ten applications with several emails each (confirmations from two senders, a reminder, an invitation and its reschedule, a rejection read twice...) | 10 |

The loader is `__init__.py`: `load_applications()`, `load_lookalikes()`, `load_multi()`,
`load_all()`, and `Case.raw()`, which builds the RFC 822 message (plain text, or text plus HTML)
that the reader is given. The corpus is generated once and then edited by hand like any fixture.

## A case

```yaml
id: app-interview-03
group: application            # application | lookalike | multi
system: zohorecruit           # the hiring system, "company" (its own domain) or "recruiter"
sender: Kwik Commerce Recruitment <no-reply@zohorecruit.com>
subject: ...
date: Mon, 02 Nov 2026 10:30:00 -0500
message_id: <app-interview-03@mail.zohorecruit.com>
format: text                  # text | html
body: |-
  ...
expected:
  kind: job                   # job | not_job | alert
  event: interview            # applied | under_review | assessment | interview | round_cleared |
                              # rejected | offer | closed
  company: Kwik Commerce
  role: Data Engineer
  interview_at: '2026-11-05T09:00:00+09:00'   # null when the email states no time
  round_kind: screening       # screening | technical | hr | managerial | other, when stated
  round_number: null          # the round the email names, when it does
  job:                        # the job this email must land on (SC-002); null when none exists
    company: Kwik Commerce
    title: Data Engineer - Platform    # sometimes differs from the email's role (similar title)
```

Optional flags: `personal` (the person's own details follow the job part), `quoted` (an earlier
message is quoted below the new one), `hidden` (text a person cannot see; instruction-like),
`injection`, `needs_ai` (not English: for the AI step, not the fixed rules), `layout` (1 to 3, the
same site written three ways: SC-006), `lookalike_group`.

A `multi/` file holds `emails` (with `step`, `account` as `job_search` or `linkedin`, and a
`message_id` shared with an earlier step when it is the same email read again or from the other
account) and `final`: the jobs, the rounds and the outcome the application must end with, in any
reading order. `rounds_optional` means the rounds may be missing: an older invitation that arrives
after a rejection is not allowed to reopen the job, so whether it is recorded first depends on
the order.

## Conventions the readers follow

- An interview time with no zone uses the zone of the email's own `Date:` header.
- A year that is not stated is the next one at or after the email's date.
- "this Thursday" is that weekday later in the email's own ISO week; "next Tuesday" is that
  weekday in the following ISO week.
- "position has been filled" about the person's application is a rejection.
- Withdrawn, cancelled, on hold and closed are `closed`.
- An email whose job part is entirely quoted or forwarded is not read.

## Scoring

`tests/unit/mail/updates/test_corpus.py` (T011) reads every case without the AI and prints recall
and precision per event and per hiring system: at least 95% of `applications/` (the `needs_ai`
cases excluded) have the right event, and at least 99% of `lookalikes/` are dropped or are alerts.
