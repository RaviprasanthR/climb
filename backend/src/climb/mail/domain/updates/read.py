"""One email in, what it says about the person's applications out (007 FR-001..FR-007). Pure.

``quoted → cut → gate → events → parts → when``. The fixed readers of 004 run first where they
apply (a known site's "you applied" mail); everything else is read by wording alone. Only the
subject and the cut opening lines are ever looked at, and nothing here keeps any of them: the
caller stores what it needs (company, role, event, time) and a cleaned subject of a job email.

``kind``: ``update`` has an event; ``alert`` is job-alert wording (the alert path handles it);
``not_job`` is dropped; ``unsure`` goes to the AI step, never straight to a change.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from climb.mail.domain.confirmations.classify import classify, invites
from climb.mail.domain.confirmations.cut import cut
from climb.mail.domain.confirmations.readers import read_confirmation
from climb.mail.domain.mime import Link
from climb.mail.domain.updates.events import Event, read_event
from climb.mail.domain.updates.gate import OPENING_LINES, judge
from climb.mail.domain.updates.parts import read_parts
from climb.mail.domain.updates.quoted import cut_quoted
from climb.mail.domain.updates.when import read_when

Kind = Literal["update", "alert", "not_job", "unsure"]
# the events whose email states a time to meet
_TIMED: Final = frozenset({"interview", "round_cleared"})


@dataclass(frozen=True, slots=True)
class ReadUpdate:
    kind: Kind
    event: Event | None = None
    company: str | None = None
    role: str | None = None
    round_number: int | None = None
    interview_at: datetime | None = None
    subject_shape: str | None = None
    read_by: Literal["fixed", "rules", "correction", "ai"] = "rules"


def opening_of(lines: Sequence[str]) -> list[str]:
    """The lines every reader (rules and AI) looks at: quoted text and the person's own details
    are already cut, and only the opening is kept (FR-002, FR-008)."""
    return cut(cut_quoted(lines))[:OPENING_LINES]


def read_update(
    sender: str,
    subject: str,
    lines: Sequence[str],
    sent: datetime,
    *,
    site: str | None = None,
    links: Sequence[Link] = (),
) -> ReadUpdate:
    """Read one email. ``lines`` are the flattened text lines, ``sent`` the email's own ``Date:``
    (with its offset), ``site`` the built-in site the sender belongs to, if any."""
    opening = cut(cut_quoted(lines))
    if site is not None and classify(subject, opening) == "confirmation":
        job = read_confirmation(site, subject, opening, links, sent)
        if job is not None:  # a fixed reader knows this layout (004)
            return ReadUpdate("update", "applied", job.company, job.title, read_by="fixed")
    text = "\n".join([subject, *opening[:OPENING_LINES]])
    verdict = judge(sender, subject, opening)
    if verdict == "not_job":
        return ReadUpdate("alert" if invites(text) else "not_job")
    parts = read_parts(sender, subject, opening)
    event = read_event(subject, opening) if verdict == "job" else None
    if event is None:
        return ReadUpdate("unsure", None, parts.company, parts.role, parts.round_number)
    when = read_when(subject, opening, sent) if event in _TIMED else None
    return ReadUpdate("update", event, parts.company, parts.role, parts.round_number, when)
