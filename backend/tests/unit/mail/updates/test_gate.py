"""007 T007 (FR-002, FR-003, R2): is the email about the person's own job application?

The examples are written here, not taken from the corpus, so the gate is held to general wording.
"""

from __future__ import annotations

import pytest

from climb.mail.domain.updates.gate import judge

ATS = "Initech <no-reply@greenhouse.io>"
COMPANY = "Initech Careers <careers@initech.example.invalid>"
RECRUITER = "Sam Reyes <sam.reyes@mailbox.example.invalid>"
OTHER = "Someone <hello@somewhere.example.invalid>"


@pytest.mark.parametrize(
    ("sender", "subject", "lines"),
    [
        (
            ATS,
            "Your application to Initech",
            ["Thanks for applying for the Backend Engineer role."],
        ),
        (COMPANY, "Update on your application", ["We will not be moving forward, unfortunately."]),
        (
            COMPANY,
            "Interview invitation",
            ["We would like to invite you to an interview for the Data Analyst position."],
        ),
        (
            RECRUITER,
            "Quick chat?",
            ["I found your profile and would like an interview for a Platform Engineer role."],
        ),
        (
            COMPANY,
            "Next steps",
            ["Thanks for your application. Please complete the assessment for the Designer role."],
        ),
        (
            ATS,
            "Congratulations",
            ["We are pleased to offer you the position of QA Engineer. See the offer letter."],
        ),
        (COMPANY, "Your candidacy", ["You have been moved to the next round of interviews."]),
        (
            ATS,
            "Application received: Loan Officer",
            ["Your application for the Loan Officer position at Initech Bank was received."],
        ),
    ],
)
def test_FR002_wording_about_the_persons_own_application_is_a_job_email(
    sender: str, subject: str, lines: list[str]
) -> None:
    assert judge(sender, subject, lines) == "job"


@pytest.mark.parametrize(
    ("subject", "lines"),
    [
        (
            "Your loan application is approved",
            ["Your personal loan application has been approved."],
        ),
        ("Update on your credit card application", ["Your application is under review."]),
        ("Visa interview scheduled", ["Your visa interview is on Monday. Bring your passport."]),
        ("Unfortunately, your order was delayed", ["We are sorry. Your parcel will arrive late."]),
        ("Tips for your next interview", ["Our weekly newsletter. Unsubscribe at any time."]),
        ("Webinar: ace your interview", ["Register now for our free webinar."]),
        ("Special offer just for you", ["We are pleased to offer you 20% off. Shop now."]),
        ("Your tenancy application", ["The landlord is reviewing your rental application."]),
        (
            "Admission interview",
            ["The admissions office invites you to an interview for the MSc programme."],
        ),
        ("Course enrolment", ["Your application to the bootcamp is received. Upskill today."]),
        ("A recruiter viewed your profile", ["Complete your profile to appear in more searches."]),
    ],
)
def test_FR002_the_same_words_about_something_else_are_dropped(
    subject: str, lines: list[str]
) -> None:
    assert judge(OTHER, subject, lines) == "not_job"


def test_FR003_a_job_alert_is_never_a_job_email() -> None:
    lines = ["Jobs recommended for you:", "Backend Engineer - Initech - Bengaluru", "Apply now"]
    assert (
        judge("LinkedIn <jobalerts-noreply@linkedin.com>", "5 new jobs for Backend Engineer", lines)
        == "not_job"
    )
    assert (
        judge("Indeed <alert@indeed.com>", "Hiring now: 12 openings", ["Explore jobs near you."])
        == "not_job"
    )


def test_R2_a_hiring_system_sender_strengthens_a_weak_reading() -> None:
    lines = ["Your profile has been shared with the team."]
    assert judge(ATS, "An update", lines) != judge(OTHER, "An update", lines)


def test_R2_a_hiring_system_cannot_rescue_non_job_words_alone() -> None:
    assert judge(ATS, "Webinar: interview tips", ["Register now. Unsubscribe."]) != "job"


def test_FR002_an_email_with_nothing_about_an_application_is_dropped() -> None:
    assert judge(OTHER, "Hello", ["Nice to meet you."]) == "not_job"
    assert judge(OTHER, "", []) == "not_job"


def test_FR002_only_the_subject_and_opening_lines_count() -> None:
    far = [
        *(["Filler line."] * 12),
        "Unfortunately we will not be moving forward with your application.",
    ]
    assert judge(OTHER, "Hello", far) == "not_job"
