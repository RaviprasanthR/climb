"""007 T011 (FR-001..FR-008): quoted -> cut -> gate -> events -> parts -> when, composed."""

from __future__ import annotations

from datetime import UTC, datetime

from climb.mail.domain.updates.read import read_update

SENT = datetime(2026, 11, 2, 10, 30, tzinfo=UTC)
ATS = "Wayne Labs Careers <no-reply@greenhouse.io>"


def test_FR004_an_interview_email_gives_the_event_the_parts_and_the_time() -> None:
    got = read_update(
        ATS,
        "Interview invitation - Backend Engineer at Wayne Labs",
        ["We would like to invite you to an interview.", "When: Friday 6 Nov, 3 pm UTC"],
        SENT,
    )

    assert (got.kind, got.event) == ("update", "interview")
    assert (got.company, got.role) == ("Wayne Labs", "Backend Engineer")
    assert got.interview_at == datetime(2026, 11, 6, 15, tzinfo=UTC)


def test_FR006_only_a_meeting_event_reads_a_time() -> None:
    got = read_update(
        ATS,
        "Your application at Wayne Labs for Backend Engineer",
        ["Thanks for applying.", "Applied on 5 Nov at 9 am UTC."],
        SENT,
    )

    assert got.event == "applied"
    assert got.interview_at is None


def test_FR003_job_alert_wording_is_an_alert_and_not_an_update() -> None:
    got = read_update(
        "LinkedIn <jobalerts-noreply@linkedin.com>",
        "5 new jobs for Backend Engineer",
        ["Jobs recommended for you", "Backend Engineer - Wayne Labs", "Apply now"],
        SENT,
    )

    assert got.kind == "alert"
    assert got.event is None


def test_FR002_wording_about_something_else_is_not_a_job_email() -> None:
    got = read_update(
        "Bank <no-reply@bank.example.invalid>",
        "Update on your loan application",
        ["Unfortunately we cannot approve your loan application."],
        SENT,
    )

    assert got.kind == "not_job"
    assert (got.event, got.company, got.role) == (None, None, None)


def test_FR007_a_job_email_the_rules_cannot_place_goes_to_the_ai() -> None:
    got = read_update(
        ATS, "A note from Wayne Labs", ["Your profile has been shared with the team."], SENT
    )

    assert got.kind == "unsure"
    assert got.event is None
    assert got.company == "Wayne Labs"


def test_R6_a_quoted_earlier_message_is_never_read() -> None:
    lines = [
        "Thanks, we will let you know.",
        "On Mon, 2 Nov 2026 at 09:00, Wayne Labs <jobs@wayne.example.invalid> wrote:",
        "> Unfortunately we will not be moving forward with your application.",
    ]

    got = read_update(ATS, "Re: Backend Engineer at Wayne Labs", lines, SENT)

    assert got.event != "rejected"


def test_FR008_what_follows_the_job_part_is_never_read() -> None:
    lines = [
        "We have received your application for Backend Engineer.",
        "Name: Jane Doe",
        "Phone: +91 90000 00000",
        "Unfortunately we will not be moving forward.",
    ]

    got = read_update(ATS, "Thank you for applying to Wayne Labs", lines, SENT)

    assert got.event == "applied"  # the "unfortunately" line is below the person's own details


def test_FR005_a_known_site_confirmation_is_read_by_its_fixed_reader_first() -> None:
    got = read_update(
        "LinkedIn <jobs-noreply@linkedin.com>",
        "Jane, your application was sent to Wayne Labs",
        ["Your application was sent to Wayne Labs", "Backend Engineer", "Wayne Labs · Remote"],
        SENT,
        site="linkedin",
    )

    assert (got.kind, got.event, got.read_by) == ("update", "applied", "fixed")
    assert got.company == "Wayne Labs"
    assert got.role == "Backend Engineer"
