"""The shape of a subject, the key a remembered correction is found by (007 R10). Pure.

Two emails from one sender that differ only in the company, the role or a number have the same
shape, so a correction made on one is applied to the next.
"""

from __future__ import annotations

import re
from typing import Final

from climb.mail.domain.updates.subject import SUBJECT_MAX, clean_subject

_QUOTE: Final = re.compile(r"\s>.*$")
_DIGITS: Final = re.compile(r"\d+")


def _swap(text: str, word: str | None, marker: str) -> str:
    if not word or not word.strip():
        return text
    return re.sub(re.escape(word.strip()), marker, text, flags=re.IGNORECASE)


def subject_shape(subject: str, company: str | None, role: str | None) -> str:
    text = _QUOTE.sub("", clean_subject(subject)).lower()
    # The role first: it often contains the company's name.
    text = _swap(text, role, "<role>")
    text = _swap(text, company, "<company>")
    text = _DIGITS.sub("#", text)
    return " ".join(text.split())[:SUBJECT_MAX]
