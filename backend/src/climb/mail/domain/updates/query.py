"""The one Gmail search an updates check sends (007 FR-001, R1). Pure.

``{from:(<known senders>) "phrase" "phrase" ...} -from:me -in:chats after:<epoch>``. In Gmail's
search, braces mean "any of": an email from a known confirmation sender, or one whose subject or
body has one of the fixed hiring phrases. Gmail does the matching, so mail with none of these
words is never fetched. The person's own sent mail and chats are left out.

Nothing but a validated address and a phrase from the fixed list can get into the text, and the
reader checks the finished text again (``is_updates_query``) before it asks Gmail anything.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Final

from climb.mail.domain.senders import WINDOW, normalize_address, window_start

PHRASES: Final = (
    "your application",
    "thank you for applying",
    "thanks for applying",
    "application received",
    "we received your application",
    "application status",
    "application update",
    "job application",
    "your candidacy",
    "under review",
    "unfortunately",
    "not moving forward",
    "move forward",
    "other candidates",
    "not selected",
    "regret to inform",
    "position has been filled",
    "next round",
    "next steps",
    "your interview",
    "interview",
    "assessment",
    "coding challenge",
    "online test",
    "take-home",
    "offer letter",
    "pleased to offer",
    "offer of employment",
    "hiring team",
    "recruiter",
    "thank you for your interest",
    "update on your",
    "application outcome",
    "test invitation",
    "no longer available",
    "on hold",
    "hiring paused",
    "phone screen",
    "through to round",
    "you passed",
    "congratulations on passing",
    "job offer",
    "extending an offer",
    "your offer",
)
_SENDER: Final = r"[a-z0-9@._%+\-]+"
_UPDATES_QUERY: Final = re.compile(
    rf"^\{{(?:from:\((?P<senders>{_SENDER}(?: OR {_SENDER})*)\) )?"
    r'(?P<phrases>"[a-z -]+"(?: "[a-z -]+")*)\}'
    r" -from:me -in:chats after:\d{1,12}$"
)


def build_updates_query(
    addresses: Sequence[str], now: datetime, not_before: datetime | None = None
) -> str:
    """The updates search for the last 24 hours (not before ``not_before``, 005 R6)."""
    clean = sorted({normalize_address(address) for address in addresses})
    since = window_start(now) + WINDOW - WINDOW
    if not_before is not None:
        since = max(since, not_before)
    terms = [f"from:({' OR '.join(clean)})"] if clean else []
    terms += [f'"{phrase}"' for phrase in PHRASES]
    return f"{{{' '.join(terms)}}} -from:me -in:chats after:{int(since.timestamp())}"


def is_updates_query(query: str) -> bool:
    """True only for what ``build_updates_query`` makes: valid addresses, phrases from the fixed
    list, the exclusions and a time, nothing else."""
    match = _UPDATES_QUERY.match(query)
    if match is None:
        return False
    for term in (match.group("senders") or "").split(" OR "):
        if term:
            try:
                if normalize_address(term) != term:
                    return False
            except ValueError:
                return False
    phrases = re.findall(r'"([^"]+)"', match.group("phrases"))
    return bool(phrases) and all(p in PHRASES for p in phrases)
