"""007 T010 (FR-006, R5): the interview date and time an email states."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from climb.mail.domain.updates.when import read_when

IST = timezone(timedelta(hours=5, minutes=30))
# Monday 2 November 2026, as the recruiter's mail system stamped it (+01:00)
SENT = datetime(2026, 11, 2, 10, 30, tzinfo=timezone(timedelta(hours=1)))


def at(
    day: int, hour: int, minute: int = 0, month: int = 11, zone: timezone | None = None
) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=zone or SENT.tzinfo)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Your interview is on 12 November 2026 at 15:00 UTC.", at(12, 15, zone=UTC)),
        ("Your interview is on November 12th at 3 pm GMT.", at(12, 15, zone=UTC)),
        ("Interview on Dec 12 at 3:30 PM IST", at(12, 15, 30, month=12, zone=IST)),
        (
            "Interview: 2026-12-02 11:45 SGT",
            at(2, 11, 45, month=12, zone=timezone(timedelta(hours=8))),
        ),
        (
            "Your interview is set for 5th November at 17:15 EST.",
            at(5, 17, 15, zone=timezone(timedelta(hours=-5))),
        ),
        (
            "The call is on Wednesday, 2 December 2026 at 4:30 PM PST",
            at(2, 16, 30, month=12, zone=timezone(timedelta(hours=-8))),
        ),
        ("The call is on 13/11 at 9:00", at(13, 9)),
        ("The call is on 11/25 at 9:00", at(25, 9)),
        ("Your interview is at 14:00 UTC+05:30 on 20 November.", at(20, 14, zone=IST)),
        (
            "Interview at 9 am UTC-08:00 on 20 November",
            at(20, 9, zone=timezone(timedelta(hours=-8))),
        ),
    ],
)
def test_FR006_a_stated_date_and_time_is_read_in_the_stated_zone(
    text: str, expected: datetime
) -> None:
    assert read_when("", [text], SENT) == expected


def test_R5_no_zone_means_the_emails_own_date_header_offset() -> None:
    assert read_when("", ["Your interview is on 12 November at 3 pm."], SENT) == at(12, 15)
    assert read_when(
        "", ["Your interview is on 12 November at 3 pm."], SENT
    ).utcoffset() == timedelta(hours=1)  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Your interview is this Friday at 12:15 PM CET.",
            at(6, 12, 15, zone=timezone(timedelta(hours=1))),
        ),
        ("Your interview is next Tuesday at 10:00.", at(10, 10)),
        ("Your interview is on Thursday at 4 pm.", at(5, 16)),
        ("Your interview is tomorrow at 9:30 AM.", at(3, 9, 30)),
        ("Your interview is today at 5 pm.", at(2, 17)),
    ],
)
def test_R5_weekday_words_are_relative_to_the_emails_own_date(
    text: str, expected: datetime
) -> None:
    assert read_when("", [text], SENT) == expected


def test_R5_this_means_later_in_the_same_iso_week_and_never_the_past() -> None:
    wednesday = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
    assert read_when("", ["Your interview is this Friday at 3 pm."], wednesday) == datetime(
        2026, 11, 6, 15, tzinfo=UTC
    )
    assert read_when("", ["Your interview is this Monday at 3 pm."], wednesday) is None


def test_R5_a_year_not_stated_is_the_next_one_at_or_after_the_email_date() -> None:
    late = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    assert read_when("", ["Your interview is on 5 January at 3 pm."], late) == datetime(
        2027, 1, 5, 15, tzinfo=UTC
    )
    assert read_when("", ["Your interview is on 28 December at 3 pm."], late) == datetime(
        2026, 12, 28, 15, tzinfo=UTC
    )


@pytest.mark.parametrize(
    "text",
    [
        "Your interview is set for a time we will confirm shortly.",  # no date, no time
        "Your interview is on 12 November.",  # a date and no time
        "Your interview is at 3 pm.",  # a time and no date
        "Your interview is on 31 February at 3 pm.",  # an impossible date
        "Your interview is on 12 November at 3 pm XYZT.",  # a zone nobody mapped
        "Your interview is on 12 November at 25:00.",  # not a time
        "Are you available Thursday?",
    ],
)
def test_EC_anything_unclear_gives_no_time(text: str) -> None:
    assert read_when("", [text], SENT) is None


def test_EC_a_date_in_a_sentence_that_is_not_about_a_meeting_is_ignored() -> None:
    assert read_when("", ["Applied on 18 November at 9:00."], SENT) is None


def test_EC_the_subject_can_hold_the_time() -> None:
    assert read_when("Interview on 12 November at 3 pm", ["Details inside."], SENT) == at(12, 15)


def test_EC_the_time_of_an_email_without_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        read_when("", ["x"], datetime(2026, 11, 2, 10, 30))  # noqa: DTZ001
