"""What a request without a listed job needs (feature 008, FR-001, FR-002, FR-004, FR-006). Pure.

A request is for a LinkedIn post or for a job posting outside the list. Every text is the person's
own: trimmed, control characters removed, length-limited, kept as plain text. A link must be a web
link; Climb never opens or fetches it. The two keys decide "same person, same link" (FR-005), by the
same rule contacts use (002b); they are written here because connections may not import search.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Final
from urllib.parse import urlsplit

from climb.platform.untrusted.sanitize import sanitize

REASONS: Final = ("post", "posting")
LIMITS: Final = {
    "recipient_name": 200,
    "recipient_role": 120,
    "recipient_profile_link": 500,
    "source_link": 2_000,
    "source_title": 200,
    "source_company": 120,
    "note": 5000,  # a whole pasted LinkedIn post (0038)
}
_SPACE: Final = re.compile(r"\s")


class ReasonError(ValueError):
    """``missing_field``, ``invalid_link``, ``too_long``, ``date_in_future``, ``invalid_reason``."""

    def __init__(self, reason: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.field = field


@dataclass(frozen=True, slots=True)
class OutsideRequest:
    reason: str
    recipient_name: str
    source_link: str
    sent_on: date
    recipient_key: str
    source_key: str
    recipient_role: str | None = None
    recipient_profile_link: str | None = None
    source_title: str | None = None
    source_company: str | None = None
    note: str | None = None


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = sanitize(text).text
    return cleaned or None


def _web_link(raw: str) -> str | None:
    """The link when it is an ``http(s)`` link with a host and no spaces, else None."""
    if _SPACE.search(raw):
        return None
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return raw


def name_key(name: str) -> str:
    """Lower-case, accents, punctuation and spaces removed: who the person is."""
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if c.isalnum() and not unicodedata.combining(c)).lower()


def link_key(url: str) -> str:
    """Host without ``www.`` plus path; no scheme, query, fragment or final slash; lower-case."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    return f"{host}{parts.path.rstrip('/')}".lower()


def _text(field: str, value: str | None, *, required: bool = False) -> str | None:
    cleaned = _clean(value)
    if cleaned is None:
        if required:
            raise ReasonError("missing_field", f"{field} is needed.", field)
        return None
    if len(cleaned) > LIMITS[field]:
        raise ReasonError("too_long", f"{field} is longer than {LIMITS[field]} characters.", field)
    return cleaned


def _link(field: str, value: str | None, *, required: bool = False) -> str | None:
    cleaned = _clean(value)
    if cleaned is None:
        if required:
            raise ReasonError("missing_field", f"{field} is needed.", field)
        return None
    if len(cleaned) > LIMITS[field] or _web_link(cleaned) is None:  # too long counts as invalid
        raise ReasonError("invalid_link", f"{field} is not a web link of a usable length.", field)
    return cleaned


def check_outside(
    *,
    reason: str,
    recipient_name: str | None,
    source_link: str | None,
    today: date,
    source_title: str | None = None,
    source_company: str | None = None,
    recipient_role: str | None = None,
    recipient_profile_link: str | None = None,
    note: str | None = None,
    sent_on: date | None = None,
) -> OutsideRequest:
    if reason not in REASONS:
        raise ReasonError("invalid_reason", "A request without a job is for a post or a posting.")
    name = _text("recipient_name", recipient_name, required=True)
    link = _link("source_link", source_link, required=True)
    title = _text("source_title", source_title, required=reason == "posting")
    company = _text("source_company", source_company, required=reason == "posting")
    day = sent_on or today
    if day > today:
        raise ReasonError("date_in_future", "The date cannot be in the future.", "sent_on")
    assert name is not None  # required above
    assert link is not None
    return OutsideRequest(
        reason=reason,
        recipient_name=name,
        source_link=link,
        sent_on=day,
        recipient_key=name_key(name),
        source_key=link_key(link),
        recipient_role=_text("recipient_role", recipient_role),
        recipient_profile_link=_link("recipient_profile_link", recipient_profile_link),
        source_title=title,
        source_company=company,
        note=_text("note", note),
    )
