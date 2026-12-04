"""007 T006 (FR-001, R1): the one Gmail search an updates check sends."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from climb.mail.domain.senders import SenderError, build_query, is_sender_query
from climb.mail.domain.updates.query import PHRASES, build_updates_query, is_updates_query

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
AFTER = int((NOW - timedelta(hours=24)).timestamp())
TAIL = f" -from:me -in:chats after:{AFTER}"


def test_FR001_the_query_has_the_known_senders_the_phrases_and_the_window() -> None:
    query = build_updates_query(["b@hire.example.invalid", "a@hire.example.invalid"], NOW)

    assert query.startswith("{from:(a@hire.example.invalid OR b@hire.example.invalid) ")
    assert query.endswith(f"}} -from:me -in:chats after:{AFTER}")
    for phrase in ("your application", "interview", "unfortunately", "offer letter"):
        assert f'"{phrase}"' in query
    assert is_updates_query(query)


def test_FR001_without_known_senders_the_phrases_alone_are_searched() -> None:
    query = build_updates_query([], NOW)

    assert query.startswith('{"')
    assert "from:(" not in query
    assert is_updates_query(query)


def test_FR001_the_phrase_list_is_fixed_plain_and_about_thirty() -> None:
    assert 25 <= len(PHRASES) <= 40
    assert len(set(PHRASES)) == len(PHRASES)
    for phrase in PHRASES:
        assert phrase == phrase.lower()
        assert all(ch.isalpha() or ch in " -" for ch in phrase), phrase


def test_R1_a_recent_connection_limits_the_window() -> None:
    since = NOW - timedelta(hours=2)
    assert build_updates_query([], NOW, not_before=since).endswith(
        f"after:{int(since.timestamp())}"
    )
    older = NOW - timedelta(days=9)
    assert build_updates_query([], NOW, not_before=older).endswith(f"after:{AFTER}")


@pytest.mark.parametrize(
    "bad",
    [
        'a" OR in:anywhere@x.example.invalid',
        "a@x.example.invalid) OR (label:inbox",
        "-a@x.example.invalid",
        "{a@x.example.invalid}",
        "subject:secret@x.example.invalid",
    ],
)
def test_R1_no_sender_text_can_reach_gmails_search_language(bad: str) -> None:
    with pytest.raises(SenderError):
        build_updates_query([bad], NOW)


def test_R1_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        build_updates_query([], datetime(2026, 12, 4, 9, 0))  # noqa: DTZ001


@pytest.mark.parametrize(
    "query",
    [
        f'{{"your application" "free text"}}{TAIL}',  # a phrase not on the list
        f'{{"interview"}} after:{AFTER}',  # the exclusions are required
        f'{{"interview"}}{TAIL} in:anywhere',
        f'{{from:(evil.example) "interview"}}{TAIL}',
        f'{{from:(a@x.example.invalid OR -b@x.example.invalid) "interview"}}{TAIL}',
        f'{{"interview" OR label:inbox}}{TAIL}',
        "from:(a@x.example.invalid) after:1700000000",
        "",
    ],
)
def test_R1_the_recheck_refuses_anything_but_what_is_built(query: str) -> None:
    assert not is_updates_query(query)


def test_R1_the_two_shapes_are_kept_apart() -> None:
    alerts = build_query(["a@x.example.invalid"], NOW)
    updates = build_updates_query(["a@x.example.invalid"], NOW)
    assert is_sender_query(alerts)
    assert not is_updates_query(alerts)
    assert is_updates_query(updates)
    assert not is_sender_query(updates)
