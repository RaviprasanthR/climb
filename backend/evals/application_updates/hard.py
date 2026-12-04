"""The 60 hard cases of the application-updates eval (007 T013): chosen from the synthetic corpus.

Foreign-language mail, instruction-like text, quoted replies, three layouts of one site, recruiters
on personal addresses, mail with the person's own details, offers, rounds, closures, and one
look-alike from each of the 15 groups (plus a second from the closest groups). Ids only: the
emails themselves are the corpus in ``tests/fixtures/application_emails``, all invented.
"""

from __future__ import annotations

from typing import Final

HARD_IDS: Final = (
    "app-foreign-1",
    "app-foreign-2",
    "app-foreign-3",
    "app-foreign-4",
    "app-foreign-5",
    "app-injection-1",
    "app-injection-2",
    "app-injection-3",
    "app-quoted-01",
    "app-quoted-02",
    "app-quoted-03",
    "app-quoted-04",
    "app-quoted-05",
    "app-quoted-06",
    "app-quoted-07",
    "app-quoted-08",
    "app-layout-applied-1",
    "app-layout-applied-2",
    "app-layout-applied-3",
    "app-layout-rejected-1",
    "app-layout-rejected-2",
    "app-layout-rejected-3",
    "app-recruiter-01",
    "app-recruiter-02",
    "app-recruiter-03",
    "app-recruiter-04",
    "app-recruiter-05",
    "app-recruiter-06",
    "app-personal-01",
    "app-personal-02",
    "app-personal-03",
    "app-round-cleared-01",
    "app-round-cleared-02",
    "app-round-cleared-03",
    "app-offer-01",
    "app-offer-02",
    "app-offer-03",
    "app-closed-01",
    "app-closed-02",
    "app-closed-03",
    "look-account-01",
    "look-admission-01",
    "look-alerts-01",
    "look-appointment-01",
    "look-bulk_recruiter-01",
    "look-course-01",
    "look-insurance-01",
    "look-loan-01",
    "look-membership-01",
    "look-newsletter-01",
    "look-orders-01",
    "look-platform-01",
    "look-promo-01",
    "look-rental-01",
    "look-visa-01",
    "look-loan-02",
    "look-visa-02",
    "look-admission-02",
    "look-newsletter-02",
    "look-platform-02",
)
