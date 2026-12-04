"""Cut quoted earlier messages and forwarded blocks before any reading (007 R6, EC thread).

A reply chain repeats the invitation or the rejection below the new message. Reading it again
would apply the same event twice, so everything from the first quote marker on is dropped. Pure.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

_WROTE: Final = re.compile(r"^On\b.{0,300}\bwrote:?\s*$", re.IGNORECASE)
_ON: Final = re.compile(r"^On\b", re.IGNORECASE)
_ENDS_WROTE: Final = re.compile(r"\bwrote:?\s*$", re.IGNORECASE)
_MARKER: Final = re.compile(
    r"^(?:-{2,}\s*(?:original message|forwarded message)\s*-{2,}"
    r"|begin forwarded message:?)\s*$",
    re.IGNORECASE,
)
_HEADER_BLOCK: Final = re.compile(r"^from:\s*\S", re.IGNORECASE)
_HEADER_NEIGHBOUR: Final = re.compile(r"^(?:sent|date|to|subject|cc):", re.IGNORECASE)
_HEADER_LOOKAHEAD: Final = 4
_QUOTE: Final = re.compile(r"^>")


def _is_header_block(lines: Sequence[str], at: int) -> bool:
    """``From:`` followed closely by another header line, as in a quoted or forwarded message. A
    lone ``From: the hiring team`` line is ordinary text."""
    if not _HEADER_BLOCK.match(lines[at].strip()):
        return False
    return any(
        _HEADER_NEIGHBOUR.match(line.strip()) for line in lines[at + 1 : at + 1 + _HEADER_LOOKAHEAD]
    )


def cut_quoted(lines: Sequence[str]) -> list[str]:
    """The lines before the first quote marker."""
    for index, raw in enumerate(lines):
        line = raw.strip()
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        wrapped = _ON.match(line) and _ENDS_WROTE.search(following) is not None
        if (
            _WROTE.match(line)
            or wrapped
            or _MARKER.match(line)
            or _is_header_block(lines, index)
            or (_QUOTE.match(line) and _QUOTE.match(following))
        ):
            return list(lines[:index])
    return list(lines)
