"""One key for one email (007 R9, FR-014). Pure.

Gmail message ids differ between the two connected accounts, so the same email read from both
would look like two. The key is the SHA-256 of the ``Message-ID`` header, which both copies share,
or, when the header is missing, of the sender, date and subject. Only the hash is kept.
"""

from __future__ import annotations

import hashlib
from typing import Final

_SEPARATOR: Final = "\x1f"


def _fold(value: str) -> str:
    return " ".join(value.split()).lower()


def message_key(message_id: str | None, sender: str, date: str | None, subject: str | None) -> str:
    wanted = (message_id or "").strip().strip("<>").strip().lower()
    if wanted:
        material = f"id{_SEPARATOR}{wanted}"
    else:
        material = _SEPARATOR.join(("head", _fold(sender), _fold(date or ""), _fold(subject or "")))
    return hashlib.sha256(material.encode()).hexdigest()
