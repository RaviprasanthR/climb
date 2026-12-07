"""The subject one email thread shares: reply, forward and reminder marks off, case folded."""

from __future__ import annotations

import pytest

from climb.mail.domain.updates.subject import thread_subject

BASE = "next round interview invitation : acme; backend engineer | 3-6 years"


@pytest.mark.parametrize(
    "subject",
    [
        "Next Round Interview Invitation : Acme; Backend Engineer | 3-6 Years",
        "Reminder : Next Round Interview Invitation : Acme; Backend Engineer | 3-6 Years",
        "RE: Reminder: Next Round Interview Invitation :  Acme; Backend Engineer | 3-6 Years",
        "Fwd: Gentle reminder: Next Round Interview Invitation : Acme; "
        "Backend Engineer | 3-6 Years",
    ],
)
def test_a_reminder_reply_or_forward_has_the_thread_subject(subject: str) -> None:
    assert thread_subject(subject) == BASE


def test_a_reminder_in_the_middle_is_kept() -> None:
    assert thread_subject("Interview reminder: round 2") == "interview reminder: round 2"
