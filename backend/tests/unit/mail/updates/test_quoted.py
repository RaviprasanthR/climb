"""007 T004 (R6, EC thread): quoted earlier messages and forwarded blocks never reach the reader."""

from __future__ import annotations

from climb.mail.domain.updates.quoted import cut_quoted

NEW = ["Hi Jane,", "We are sorry to tell you we will not be moving forward."]


def test_EC_thread_cuts_at_on_date_wrote() -> None:
    lines = [*NEW, "On Mon, 7 Dec 2026 at 10:00, Initech Careers <jobs@initech.example> wrote:"]
    lines += ["> Your interview is scheduled for 12 December at 15:00."]
    assert cut_quoted(lines) == NEW


def test_EC_thread_cuts_when_the_wrote_line_wraps() -> None:
    lines = [*NEW, "On Mon, 7 Dec 2026 at 10:00, Initech Careers", "<jobs@initech.example> wrote:"]
    lines += ["Please come for an interview."]
    assert cut_quoted(lines) == NEW


def test_EC_thread_cuts_at_original_message_and_forward_markers() -> None:
    for marker in (
        "-----Original Message-----",
        "----- Forwarded message -----",
        "Begin forwarded message:",
        "---------- Forwarded message ---------",
    ):
        assert cut_quoted([*NEW, marker, "We invite you to an interview."]) == NEW


def test_EC_thread_cuts_at_an_outlook_header_block() -> None:
    lines = [*NEW, "________________________________", "From: Initech <jobs@initech.example>"]
    lines += ["Sent: Monday, 7 December 2026 10:00", "Subject: Interview invitation"]
    assert cut_quoted(lines) == [*NEW, "________________________________"]


def test_EC_thread_cuts_a_run_of_quote_marks() -> None:
    lines = [*NEW, "> Unfortunately we have to reschedule", "> your interview.", "ignored"]
    assert cut_quoted(lines) == NEW


def test_EC_thread_a_lone_from_line_is_ordinary_text() -> None:
    lines = ["From: the Initech hiring team", "Your application was received."]
    assert cut_quoted(lines) == lines


def test_EC_thread_a_single_quote_mark_in_text_is_kept() -> None:
    lines = ["Salary > expectations are fine", "> 5 years of experience is not needed"]
    assert cut_quoted(lines) == lines


def test_EC_thread_a_mail_that_is_all_quoted_is_empty() -> None:
    assert cut_quoted(["-----Original Message-----", "Interview invitation"]) == []


def test_EC_thread_a_mail_without_a_quote_is_unchanged() -> None:
    assert cut_quoted(NEW) == NEW
