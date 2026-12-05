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
