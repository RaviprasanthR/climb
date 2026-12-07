"""The subject of a job email as it is stored (007 FR-008): one line, no reply or forward marks,
at most 200 characters. Only emails read as about a job are ever stored with a subject."""

from __future__ import annotations

import re
from typing import Final

from climb.mail.domain.mime import clean

SUBJECT_MAX: Final = 200
_MARKS: Final = re.compile(r"^(?:(?:re|fwd?|aw)\s*:\s*)+", re.IGNORECASE)


def clean_subject(subject: str) -> str:
    return _MARKS.sub("", clean(subject))[:SUBJECT_MAX].strip()


_THREAD_MARKS: Final = re.compile(r"^(?:(?:re|fwd?|aw|(?:gentle\s+)?reminder)\s*:\s*)+", re.I)


def thread_subject(subject: str) -> str:
    """The subject every email of one thread shares: no reply, forward or reminder marks, one
    line, case folded ("Reminder : Next round" and "RE: next round" are the same)."""
    return " ".join(_THREAD_MARKS.sub("", clean(subject)).split()).casefold()
