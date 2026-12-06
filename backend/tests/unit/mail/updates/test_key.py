"""007 T005 (R9, FR-014): one email has one key, whichever account or check reads it."""

from __future__ import annotations

from climb.mail.domain.mime import flatten_message
from climb.mail.domain.updates.key import message_key


def test_FR014_the_same_message_id_gives_the_same_key() -> None:
    a = message_key("<abc123@mail.initech.example>", "a@initech.example", "Mon, 7 Dec 2026", "Hi")
    b = message_key("abc123@mail.initech.example", "other@x.example", "another date", "other")
    assert a == b
    assert len(a) == 64
    assert set(a) <= set("0123456789abcdef")


def test_FR014_message_ids_are_compared_ignoring_case_and_spaces() -> None:
    assert message_key(" <AbC@Host> ", "s", "d", "t") == message_key("<abc@host>", "s", "d", "t")


def test_FR014_different_message_ids_give_different_keys() -> None:
    assert message_key("<a@h>", "s", "d", "t") != message_key("<b@h>", "s", "d", "t")


def test_FR014_without_a_message_id_the_sender_date_and_subject_are_used() -> None:
    a = message_key(
        None, "Jobs@Initech.example", "Mon, 7 Dec 2026 10:00 +0530", "Your  application"
    )
    b = message_key("", "jobs@initech.example", "Mon, 7 Dec 2026 10:00 +0530", "your application")
    assert a == b
    assert a != message_key(None, "jobs@initech.example", "Tue, 8 Dec 2026", "Your application")
    assert a != message_key(
        "<x@h>", "jobs@initech.example", "Mon, 7 Dec 2026 10:00 +0530", "Your application"
    )


def test_FR014_flatten_exposes_the_header_values_the_key_needs() -> None:
    raw = (
        b"From: Initech <jobs@initech.example>\r\n"
        b"Subject: Your application to Initech\r\n"
        b"Date: Mon, 7 Dec 2026 10:00:00 +0530\r\n"
        b"Message-ID: <abc123@mail.initech.example>\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Thanks for applying."
    )
    flat = flatten_message(raw)
    assert flat.message_id == "<abc123@mail.initech.example>"
    assert flat.subject == "Your application to Initech"
    assert flat.date == "Mon, 07 Dec 2026 10:00:00 +0530"  # the parser pads the day
    bare = flatten_message(b"From: a@b.example\r\n\r\nhello")
    assert (bare.message_id, bare.subject, bare.date) == (None, None, None)
