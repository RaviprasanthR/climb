"""007 T006 (FR-001): the scripted mailbox understands the updates query, and only that one."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.fixtures.application_emails import load_all

from climb.mail.domain.updates.query import build_updates_query
from climb.mail.infra.fake_gmail import FakeGmail

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
EPOCH_ZERO = datetime(1970, 1, 2, tzinfo=UTC)


def _mailbox(tmp_path: Path, own: str = "jane.doe@example.invalid") -> Path:
    (tmp_path / "messages").mkdir()
    (tmp_path / "profile.json").write_text(json.dumps({"address": own}), encoding="utf-8")
    return tmp_path


def _put(folder: Path, name: str, raw: bytes) -> None:
    (folder / "messages" / f"{name}.eml").write_bytes(raw)


def _query(senders: list[str]) -> str:
    # an old cutoff: the corpus is dated November 2026 and the fake compares with the email date
    return build_updates_query(senders, NOW).rsplit("after:", 1)[0] + "after:0"


async def test_FR001_a_phrase_in_the_subject_or_body_finds_a_message_from_any_sender(
    tmp_path: Path,
) -> None:
    folder = _mailbox(tmp_path)
    cases = {c.id: c for c in load_all()}
    for name in ("app-rejected-01", "app-interview-01", "look-loan-01", "look-newsletter-01"):
        _put(folder, name, cases[name].raw())

    page = await FakeGmail(folder).list_ids(_query([]))

    assert {"app-rejected-01", "app-interview-01"} <= set(page.ids)


async def test_FR001_a_known_sender_is_found_without_any_phrase(tmp_path: Path) -> None:
    folder = _mailbox(tmp_path)
    plain = (
        b"From: Hello <hello@hire.example.invalid>\r\nTo: x@example.invalid\r\n"
        b"Subject: Hello\r\nDate: Mon, 02 Nov 2026 10:00:00 +0000\r\n\r\nNothing to see.\r\n"
    )
    _put(folder, "plain", plain)
    reader = FakeGmail(folder)

    assert (await reader.list_ids(_query([]))).ids == []
    assert (await reader.list_ids(_query(["hello@hire.example.invalid"]))).ids == ["plain"]


async def test_FR001_the_mailboxs_own_mail_is_left_out(tmp_path: Path) -> None:
    folder = _mailbox(tmp_path)
    mine = (
        b"From: Jane Doe <jane.doe@example.invalid>\r\nTo: x@example.invalid\r\n"
        b"Subject: My interview notes\r\nDate: Mon, 02 Nov 2026 10:00:00 +0000\r\n\r\nNotes.\r\n"
    )
    _put(folder, "mine", mine)

    assert (await FakeGmail(folder).list_ids(_query([]))).ids == []


async def test_FR001_the_cutoff_is_honoured(tmp_path: Path) -> None:
    folder = _mailbox(tmp_path)
    case = next(c for c in load_all() if c.id == "app-rejected-01")
    _put(folder, case.id, case.raw())

    late = build_updates_query([], NOW)  # one day before 4 December: after the November email

    assert (await FakeGmail(folder).list_ids(late)).ids == []


@pytest.mark.parametrize(
    "query",
    [
        'from:(a@x.example.invalid) "interview" after:0',
        '{"interview"} after:0',
        '{"anything goes"} -from:me -in:chats after:0',
        "from:(a@x.example.invalid) after:0 label:inbox",
    ],
)
async def test_FR001_anything_but_the_two_known_shapes_is_refused(
    tmp_path: Path, query: str
) -> None:
    with pytest.raises(ValueError, match="query"):
        await FakeGmail(_mailbox(tmp_path)).list_ids(query)
