"""007 T009 (FR-006, R4): company, role and round from general wording, whatever the site."""

from __future__ import annotations

import pytest

from climb.mail.domain.updates.parts import COMPANY_MAX, ROLE_MAX, read_parts

ATS = "Hiring <no-reply@greenhouse.io>"
BOARD = "Indeed Apply <no-reply@indeed.com>"
RECRUITER = "Sam Reyes <sam.reyes@mailbox.example.invalid>"


@pytest.mark.parametrize(
    ("subject", "line", "company", "role"),
    [
        ("Your application to Initech", "Thanks for applying.", "Initech", None),
        ("Thank you for applying to Wayne Labs", "We got it.", "Wayne Labs", None),
        (
            "Backend Engineer at Wayne Labs - application received",
            "Thanks.",
            "Wayne Labs",
            "Backend Engineer",
        ),
        ("Wayne Labs | Data Analyst | Application received", "Hi.", "Wayne Labs", "Data Analyst"),
        (
            "Application submitted: Product Manager | Wayne Labs",
            "Hi.",
            "Wayne Labs",
            "Product Manager",
        ),
        ("Wayne Labs: interview", "Hello.", "Wayne Labs", None),
        ("Your Wayne Labs application has been received", "Hello.", "Wayne Labs", None),
        (
            "Update on your application",
            "We received your application to Wayne Labs for the QA Engineer role.",
            "Wayne Labs",
            "QA Engineer",
        ),
        (
            "Interview invitation",
            "For the position of Staff Engineer at Wayne Labs, we would like to speak.",
            "Wayne Labs",
            "Staff Engineer",
        ),
        ("Your interview with Wayne Labs is confirmed", "See you then.", "Wayne Labs", None),
        ("An update from Wayne Labs", "Thanks.", "Wayne Labs", None),
        ("Offer letter from Wayne Labs", "Congratulations.", "Wayne Labs", None),
        (
            "Re: Senior Frontend Developer at Wayne Labs",
            "Following up.",
            "Wayne Labs",
            "Senior Frontend Developer",
        ),
    ],
)
def test_FR006_company_and_role_come_from_the_subject_or_the_opening_lines(
    subject: str, line: str, company: str, role: str | None
) -> None:
    parts = read_parts(BOARD, subject, [line])

    assert parts.company == company
    assert parts.role == role


def test_FR006_a_role_is_read_in_any_case_and_without_filler_words() -> None:
    parts = read_parts(
        ATS, "Update", ["Thanks for your interest in the backend engineer role at Wayne Labs."]
    )
    assert parts.role == "backend engineer"
    assert parts.company == "Wayne Labs"


def test_FR006_the_display_name_of_a_hiring_system_address_names_the_company() -> None:
    sender = "Wayne Labs Hiring Team <no-reply@greenhouse.io>"
    assert read_parts(sender, "Application received", ["Thanks."]).company == "Wayne Labs"
    assert read_parts("Hiring Team at Wayne Labs <x@lever.co>", "Hi", []).company == "Wayne Labs"


def test_FR006_a_company_a_board_sends_for_is_named_by_via() -> None:
    sender = "Wayne Labs via Wellfound <no-reply@wellfound.com>"
    assert read_parts(sender, "Application update", ["Hello."]).company == "Wayne Labs"


def test_FR006_a_job_boards_own_name_is_not_the_company() -> None:
    assert read_parts(BOARD, "Application update", ["Hello."]).company is None


def test_FR006_the_senders_own_domain_names_the_company_last() -> None:
    sender = "Talent <talent@wayne-labs.example.invalid>"
    assert read_parts(sender, "Application update", ["Hello."]).company == "Wayne Labs"
    assert read_parts("a@initech.com", "Hello", []).company == "Initech"
    assert read_parts("a@mail.initech.co.uk", "Hello", []).company == "Initech"


def test_EC_a_recruiter_on_a_personal_address_has_no_company_from_the_address() -> None:
    assert read_parts(RECRUITER, "Quick chat", ["Hello."]).company is None
    assert read_parts("x@gmail.com", "Quick chat", ["Hello."]).company is None
    parts = read_parts(RECRUITER, "Quick chat", ["I am hiring for Wayne Labs and want to talk."])
    assert parts.company is None  # "hiring for" is not "at/to/with/from": the AI step reads it
    parts = read_parts(RECRUITER, "Quick chat", ["I am a recruiter at Wayne Labs."])
    assert parts.company == "Wayne Labs"


def test_FR006_ordinary_capitalised_words_are_not_companies() -> None:
    assert read_parts(RECRUITER, "Moved to Thursday", ["Reply by Friday."]).company is None
    assert read_parts(RECRUITER, "Update from Monday", ["Hello."]).company is None


def test_FR006_shared_words_are_not_part_of_the_company() -> None:
    parts = read_parts(RECRUITER, "Update from Wayne Labs Careers", ["Hello."])
    assert parts.company == "Wayne Labs"


def test_FR006_the_hiring_manager_is_not_a_role() -> None:
    parts = read_parts(ATS, "Update", ["The hiring manager will contact you."])
    assert parts.role is None


def test_FR006_the_company_is_cut_from_the_front_of_the_role() -> None:
    sender = "Wayne Labs <talent@wayne-labs.example.invalid>"
    parts = read_parts(sender, "Wayne Labs Backend Engineer application received", ["Thanks."])
    assert (parts.company, parts.role) == ("Wayne Labs", "Backend Engineer")


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("You are through to round 3.", 3),
        ("Your second round is on Friday.", 2),
        ("Congratulations on passing round 2. Round 3 will be held on Friday.", 3),
        ("Welcome to the 4th round.", 4),
        ("Please prepare for R2.", 2),
        ("You moved to the final round.", None),
        ("Thanks for your time.", None),
    ],
)
def test_FR006_a_round_number_is_read_from_words_and_digits(text: str, number: int | None) -> None:
    assert read_parts(ATS, "Update", [text]).round_number == number


def test_R4_values_are_bounded() -> None:
    long_name = " ".join(["Verylongname"] * 40)
    company = read_parts(ATS, f"Your application to {long_name}", ["Hello."]).company
    assert company is not None
    assert len(company) <= COMPANY_MAX
    role = read_parts(ATS, "Hi", [" ".join(["Principal"] * 80) + " Engineer"]).role
    assert role is None or len(role) <= ROLE_MAX


def test_FR003_an_application_label_in_the_subject_is_not_the_company() -> None:
    parts = read_parts(
        "Indeed Apply <no-reply@indeed.com>",
        "Indeed Application: Android Developer",
        ["Your application for Android Developer at Stark Mobility has been submitted."],
    )

    assert parts.company == "Stark Mobility"
