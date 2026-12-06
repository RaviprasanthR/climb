"""Which event is this email: applied, under review, assessment, interview, round cleared,
rejected, offer or closed (007 FR-004, FR-005, research R3)? Pure.

One ordered table of wording per event, not a template per site, so a new sender or a changed
layout still reads. The subject and the cut opening lines are searched, after quoted text is
removed. ``None`` means the wording does not decide: nothing matched, or two different events
match the subject. Those go to the AI step, never straight to a change.

Order: rejected, offer, round_cleared, interview, assessment, under_review, closed. Rejection
comes first because rejection emails often say "thank you for applying" and "your interview".
``applied`` is the weakest: it is only the answer when nothing stronger matched.
A subject event wins over a body event.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final, Literal

from climb.mail.domain.confirmations.classify import confirms

Event = Literal[
    "applied",
    "under_review",
    "assessment",
    "interview",
    "round_cleared",
    "rejected",
    "offer",
    "closed",
]
OPENING_LINES: Final = 12
_I: Final = re.IGNORECASE

# "unfortunately we had to reschedule" is an interview email, not a rejection
_RESCHEDULE_NEAR: Final = r"(?!.{0,80}\b(?:re-?schedul|postpon|move your|change the|delay))"

TABLE: Final[tuple[tuple[Event, re.Pattern[str]], ...]] = (
    (
        "rejected",
        re.compile(
            r"\bunfortunately\b"
            + _RESCHEDULE_NEAR
            + r"|not (?:be )?(?:moving|going|proceeding) forward"
            r"|not (?:be )?(?:taking|moving) (?:your application )?(?:any )?(?:further|forward)"
            r"|not (?:be )?(?:progressing|proceeding|going ahead)"
            r"|not able to (?:move|take|proceed)|unable to (?:move forward|offer you|proceed)"
            r"|(?:decided|chosen|chose|opted) to (?:move|proceed|pursue|go|not proceed)"
            r"|(?:other|another) (?:candidates?|applicants?)|selected another candidate"
            r"|not (?:been )?(?:selected|shortlisted)|unsuccessful"
            r"|regret to (?:inform|tell|let)|sorry to (?:let you know|inform|say)"
            r"|position (?:has been|was|is now) filled|role (?:has been|was) filled"
            r"|not (?:be )?extending an offer|different direction|chosen not to proceed"
            r"|will not be (?:taking|going)|difficult decision|decided not to|not to proceed"
            r"|(?:won't|wont) be (?:progressing|proceeding|moving|taking)",
            _I,
        ),
    ),
    (
        "offer",
        re.compile(
            r"(?:pleased|happy|delighted|excited|thrilled) to (?:offer|extend|share our offer)"
            r"|\boffer letter\b|\bextend(?:ing)? (?:you )?an offer\b|\boffer of employment\b"
            r"|\bjob offer\b|\byour offer\b|\bour offer\b|\boffer for\b|\boffer from\b"
            r"|pleasure to inform you that you have been selected",
            _I,
        ),
    ),
    (
        "round_cleared",
        re.compile(
            r"\b(?:cleared|passed|completed successfully|through) (?:the )?(?:\w+ )?"
            r"(?:round|stage)\b"
            r"|\bmov(?:e|es|ed|ing) (?:you |your application )?(?:forward|ahead|on) to the "
            r"(?:next|final|\w+) round"
            r"|\bnext round\b|\bprogressed to (?:the )?(?:\w+ )?round\b"
            r"|\bpass(?:ed|ing) round \d|\bthrough to round \d|\bmove ahead to\b",
            _I,
        ),
    ),
    (
        "interview",
        re.compile(
            r"\binvit\w* (?:you )?to (?:an? |our |a )?(?:[a-z-]+ ){0,3}(?:interview|call|chat)\b"
            r"|\bschedule (?:an? |your |the )?(?:[a-z-]+ )?(?:call|interview|chat)\b"
            r"|\b(?:set up|arrange) (?:an? |your )?(?:[a-z-]+ )?(?:phone screen|call|interview)\b"
            r"|\binterview (?:scheduled|confirmed|invitation|rescheduled|reminder|details|time)\b"
            r"|\binterview\b.{0,80}\b(?:is|has been|are) (?:confirmed|rescheduled|scheduled|set)\b"
            r"|\bphone screen\b|\bmeet the team\b|\bonsite\b|\bvideo interview\b"
            r"|\bcalendar invitation\b|\bconversation with the team\b"
            r"|\b(?:love|like) to (?:speak|chat|talk) with you\b"
            r"|\bconfirming (?:your|the) interview\b|\bwe have you down for\b"
            r"|\breminder\b.{0,40}\binterview\b"
            r"|\byour (?:\w+ ){0,2}interview (?:is|will be) (?:now )?(?:on|at|held|moved)\b"
            r"|\bre-?schedul\w*\b.{0,60}\binterview\b|\binterview\b.{0,60}\bre-?schedul",
            _I,
        ),
    ),
    (
        "assessment",
        re.compile(
            r"\bassessments?\b|\bcoding (?:challenge|test|exercise)\b|\btake-?home\b"
            r"|\bhackerrank\b|\bcodility\b|\bonline test\b|\baptitude\b|\btechnical test\b"
            r"|\bskills? test\b|\binvited to take a test\b|\b(?:short|following|your) assignment\b",
            _I,
        ),
    ),
    (
        "under_review",
        re.compile(
            r"\bunder review\b|\bin review\b|\breviewing your (?:application|profile)\b"
            r"|\bbeing (?:considered|reviewed)\b|\bapplication status\b|\bviewed your application\b"
            r"|\breview stage\b|\bstill going through applications\b"
            r"|\blooking at your application\b",
            _I,
        ),
    ),
    (
        "closed",
        re.compile(
            r"\b(?:job|position|role|requisition|hiring|opening)\b.{0,60}"
            r"\b(?:closed|cancel+ed|withdrawn|on hold|paused|no longer available)\b"
            r"|\bno longer (?:available|accepting applications)\b"
            r"|\bwithdrawn your application\b|\byou(?: have|'ve)? withdrawn\b"
            r"|\bapplication (?:was |has been )?withdrawn\b|\bwithdrawal\b"
            r"|\bhas been (?:closed|cancel+ed)\b|\bon hold\b|\bhiring paused\b",
            _I,
        ),
    ),
)
_ORDER: Final = tuple(event for event, _ in TABLE)
# more ways to say "we have your application" than the 004 wording knows
_APPLIED_EXTRA: Final = re.compile(
    r"taking the time to appl(?:y|ication)|confirm (?:that )?we have your application"
    r"|have your application|thank(?:s| you) for your interest in",
    _I,
)


def events_in(text: str) -> list[Event]:
    return [event for event, pattern in TABLE if pattern.search(text)]


def read_event(subject: str, lines: Sequence[str]) -> Event | None:
    """The event the email states, or ``None`` when the wording does not decide."""
    opening = "\n".join(lines[:OPENING_LINES])
    in_subject = events_in(subject)
    if len(in_subject) == 1:
        return in_subject[0]
    if len(in_subject) > 1:  # two events in the subject: rejection first, else unsure
        return "rejected" if "rejected" in in_subject else None
    in_body = events_in(opening)
    if in_body:  # the first event in the fixed order wins
        return in_body[0]
    text = f"{subject}\n{opening}"
    return "applied" if confirms(text) or _APPLIED_EXTRA.search(text) else None
