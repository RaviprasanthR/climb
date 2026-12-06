"""The interview date and time an email states (007 FR-006, research R5). Pure.

Date shapes: "12 December [2026]", "Dec 12th", "2026-12-12", "12/12" (day first unless the month
would be over 12), a weekday word ("this Thursday" is later in the email's own ISO week, "next
Tuesday" is in the following one, a bare weekday is its next occurrence), "today", "tomorrow".
Times: "15:00", "3 pm", "3:00 PM". Zones: a fixed abbreviation map or ``UTC+05:30``. With no zone
the email's own ``Date:`` offset is used, so a recruiter's "3 pm" stays the recruiter's 3 pm. A
year not stated is the next one at or after the email's date. Anything unclear (no time, an
impossible date, an unknown zone) gives ``None``: the round is then added with no time.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Final

OPENING_LINES: Final = 12
# fixed map: an abbreviation can be ambiguous (IST), so only these are read, as the emails mean them
ZONES: Final[dict[str, tuple[int, int]]] = {
    "UTC": (0, 0), "GMT": (0, 0), "IST": (5, 30), "BST": (1, 0), "CET": (1, 0), "CEST": (2, 0),
    "EST": (-5, 0), "EDT": (-4, 0), "PST": (-8, 0), "PDT": (-7, 0), "SGT": (8, 0),
    "AEST": (10, 0), "JST": (9, 0),
}  # fmt: skip
_MONTHS: Final = {
    name: number
    for number, names in enumerate(
        (
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
            ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
            ("september", "sept", "sep"), ("october", "oct"), ("november", "nov"),
            ("december", "dec"),
        ),
        start=1,
    )
    for name in names
}  # fmt: skip
_WEEKDAYS: Final = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
)  # fmt: skip
_I: Final = re.IGNORECASE
_MONTH: Final = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAY_MONTH: Final = re.compile(
    rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{_MONTH})\b\.?(?:,?\s+(?P<y>\d{{4}})\b)?",
    _I,
)
_MONTH_DAY: Final = re.compile(
    rf"\b(?P<m>{_MONTH})\b\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y>\d{{4}})\b)?", _I
)
_ISO: Final = re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b")
_SLASH: Final = re.compile(
    r"(?<![\d/])(?P<a>\d{1,2})/(?P<b>\d{1,2})(?:/(?P<y>\d{2}|\d{4}))?(?![\d/])"
)
_WEEKDAY: Final = re.compile(rf"\b(?:(?P<rel>this|next)\s+)?(?P<wd>{'|'.join(_WEEKDAYS)})\b", _I)
_RELATIVE_DAY: Final = re.compile(r"\b(?P<day>today|tomorrow)\b", _I)
_TIME: Final = re.compile(
    r"\b(?P<h>\d{1,2})(?::(?P<min>\d{2}))?\s*(?P<ap>[ap])\.?m\b\.?"
    r"|\b(?P<h24>[01]?\d|2[0-3]):(?P<m24>[0-5]\d)\b",
    _I,
)
_OFFSET: Final = re.compile(
    r"^\s*\(?(?:UTC|GMT)\s*(?P<sign>[+-])\s*(?P<h>\d{1,2})(?::?(?P<m>\d{2}))?\)?"
)
_ABBREVIATION: Final = re.compile(r"^\s*\(?(?P<zone>[A-Z]{3,4})\)?\b")
# a sentence about a meeting is read first; any other sentence is read next, unless it is about
# the application itself ("applied on 18 November", "received on 3 Nov")
_CUE: Final = re.compile(
    r"interview|call|screen|round|assessment|test|session|meeting|chat|discussion|join us"
    r"|scheduled|confirmed|set for|calendar|invitation|rescheduled|onsite|conversation|speak",
    _I,
)
_NOT_A_MEETING: Final = re.compile(
    r"\b(?:appl(?:ied|ication)|received|sent|submitted|posted|updated)\b.{0,20}\bon\b", _I
)
_SENTENCES: Final = re.compile(r"\n|(?<=[.!?])\s+(?=[A-Z])")


def _zone(after: str, default: tzinfo) -> tzinfo | None:
    """The zone written straight after a time, the default when none is, ``None`` when unknown."""
    offset = _OFFSET.match(after)
    if offset:
        sign = -1 if offset.group("sign") != "+" else 1
        hours, minutes = int(offset.group("h")), int(offset.group("m") or 0)
        if hours > 14 or minutes > 59:
            return None
        return timezone(sign * timedelta(hours=hours, minutes=minutes))
    abbreviation = _ABBREVIATION.match(after)
    if abbreviation and abbreviation.group("zone") in ZONES:
        hours, minutes = ZONES[abbreviation.group("zone")]
        return timezone(timedelta(hours=hours, minutes=minutes))
    if abbreviation:  # three or four capitals straight after a time look like a zone nobody mapped
        return None  # shortcut: leave the time out rather than guess its zone
    return default


def _year_for(month: int, day: int, year: str | None, sent: date) -> date | None:
    try:
        if year:
            number = int(year)
            return date(number + 2000 if number < 100 else number, month, day)
        found = date(sent.year, month, day)
        return found if found >= sent else date(sent.year + 1, month, day)
    except ValueError:
        return None


def _date_in(text: str, sent: date) -> tuple[date | None, bool]:
    """The date in the text and whether one was written at all (an impossible date is written)."""
    for shape in (_ISO, _DAY_MONTH, _MONTH_DAY):
        match = shape.search(text)
        if match:
            month = int(match["m"]) if match["m"].isdigit() else _MONTHS[match["m"].lower()]
            return _year_for(month, int(match["d"]), match["y"], sent), True
    match = _SLASH.search(text)
    if match:
        first, second = int(match["a"]), int(match["b"])
        day, month = (
            (second, first) if second > 12 >= first and first <= 12 < second else (first, second)
        )
        return _year_for(month, day, match["y"], sent), True
    match = _WEEKDAY.search(text)
    if match:
        wanted = _WEEKDAYS.index(match["wd"].lower())
        monday = sent - timedelta(days=sent.weekday())
        relative = (match["rel"] or "").lower()
        if relative == "next":
            return monday + timedelta(days=7 + wanted), True
        if relative == "this":
            found = monday + timedelta(days=wanted)
            return (found if found >= sent else None), True
        return sent + timedelta(days=(wanted - sent.weekday()) % 7), True
    match = _RELATIVE_DAY.search(text)
    if match:
        return sent + timedelta(days=1 if match["day"].lower() == "tomorrow" else 0), True
    return None, False


def _read_sentence(text: str, sent: datetime) -> datetime | None:
    found_time = _TIME.search(text)
    if not found_time:
        return None
    day, written = _date_in(text, sent.date())
    if not written or day is None:
        return None
    if found_time["ap"]:
        hour = int(found_time["h"])
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if found_time["ap"].lower() == "p" else 0)
        minute = int(found_time["min"] or 0)
    else:
        hour, minute = int(found_time["h24"]), int(found_time["m24"])
    zone = _zone(text[found_time.end() :], sent.tzinfo or UTC)
    if zone is None:
        return None
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)


def read_when(subject: str, lines: Sequence[str], sent: datetime) -> datetime | None:
    """The stated interview time, in the zone the email states (or its own), or ``None``."""
    if sent.tzinfo is None or sent.utcoffset() is None:
        raise ValueError("The email's own time needs a time zone.")
    text = "\n".join([subject, *lines[:OPENING_LINES]])
    sentences = [s for s in _SENTENCES.split(text) if not _NOT_A_MEETING.search(s)]
    for sentence in [*(s for s in sentences if _CUE.search(s)), *sentences]:
        moment = _read_sentence(sentence, sent)
        if moment is not None:
            return moment
    return None
