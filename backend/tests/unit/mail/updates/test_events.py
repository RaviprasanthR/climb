"""007 T008 (FR-004, FR-005, R3): which event an email states, by wording and not by sender."""

from __future__ import annotations

import pytest

from climb.mail.domain.updates.events import read_event


@pytest.mark.parametrize(
    ("subject", "lines", "event"),
    [
        (
            "Thank you for applying",
            ["We have received your application for Data Analyst."],
            "applied",
        ),
        ("Your application is under review", ["A recruiter is looking at it."], "under_review"),
        ("Application status: in review", ["Status: in review"], "under_review"),
        ("Next step", ["Please complete the online assessment."], "assessment"),
        ("Complete your coding challenge", ["Details below."], "assessment"),
        ("Interview invitation", ["We would like to invite you to an interview."], "interview"),
        ("Let's schedule a call", ["We would love to speak with you."], "interview"),
        ("Update", ["Your interview is confirmed for Monday at 3 pm."], "interview"),
        ("Congratulations", ["You cleared the technical round."], "round_cleared"),
        ("Next round", ["Round 3 will be held on Friday."], "round_cleared"),
        ("Update", ["We are moving you forward to the final round."], "round_cleared"),
        (
            "Update on your application",
            ["Unfortunately we will not be moving forward."],
            "rejected",
        ),
        ("Application outcome", ["We have decided to pursue other candidates."], "rejected"),
        ("Update", ["We regret to inform you that you were not selected."], "rejected"),
        ("Update", ["The position has been filled."], "rejected"),
        ("We are pleased to offer you the role", ["Congratulations!"], "offer"),
        ("Your offer letter", ["Please find it attached."], "offer"),
        ("Update", ["The requisition has been cancelled and the job is closed."], "closed"),
        ("Application withdrawn", ["You have withdrawn your application."], "closed"),
        ("Hiring paused", ["The role is on hold."], "closed"),
    ],
)
def test_FR004_each_event_is_read_from_its_wording(
    subject: str, lines: list[str], event: str
) -> None:
    assert read_event(subject, lines) == event


def test_FR005_a_rejection_that_thanks_you_for_applying_is_a_rejection() -> None:
    lines = [
        "Thank you for applying to Initech and for your time.",
        "Unfortunately, we will not be moving forward with your application.",
    ]
    assert read_event("Thank you for applying", lines) == "rejected"


def test_FR005_a_rejection_that_mentions_your_interview_is_a_rejection() -> None:
    lines = [
        "Thank you for your interview with our team.",
        "After careful consideration we have decided to pursue other candidates.",
    ]
    assert read_event("About your interview", lines) == "rejected"


def test_FR005_a_rejection_does_not_become_an_offer_for_saying_offer() -> None:
    assert read_event("Update", ["We will not be extending an offer at this time."]) == "rejected"
    assert read_event("Update", ["We are unable to offer you the position."]) == "rejected"


def test_FR005_a_reschedule_that_says_unfortunately_is_still_an_interview() -> None:
    lines = ["Unfortunately we had to reschedule. Your interview is now on Friday at 4 pm."]
    assert read_event("Interview rescheduled", lines) == "interview"
    assert read_event("Update", lines) == "interview"


def test_FR005_the_subject_wins_over_the_body() -> None:
    assert read_event("Interview invitation", ["Your application is under review."]) == "interview"


def test_FR005_two_different_events_in_the_subject_do_not_decide() -> None:
    assert read_event("Online assessment and interview invitation", ["Details follow."]) is None


def test_FR005_a_rejection_in_a_two_event_subject_still_wins() -> None:
    assert read_event("Unfortunately, no interview", ["Thanks for your time."]) == "rejected"


def test_FR004_wording_that_decides_nothing_gives_none() -> None:
    assert read_event("Hello", ["Just checking in."]) is None
    assert read_event("", []) is None


def test_FR004_only_the_opening_lines_are_read() -> None:
    far = [*(["Filler."] * 14), "Unfortunately we will not be moving forward."]
    assert read_event("Hello", far) is None


def test_FR004_an_event_is_read_whatever_the_sender_or_site() -> None:
    # the reader takes no sender at all: nothing in it can depend on one
    assert read_event("Your Acme application", ["We regret to inform you that..."]) == "rejected"
