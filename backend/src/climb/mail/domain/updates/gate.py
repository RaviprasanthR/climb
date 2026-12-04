"""Is this email about the person's own job application? (007 FR-002, FR-003, research R2). Pure.

Judged from the sender, the subject and the first lines only, before anything is stored or sent
anywhere. ``not_job`` is dropped and counted; ``unsure`` goes to the AI step, never straight to a
change; ``job`` is read by the event reader. The same words ("application", "interview", "offer",
"unfortunately") appear in loans, visas, admissions, orders and newsletters, so two things must
agree: wording about an application, and something that makes it a *job* (a job title, hiring
words, a hiring system or a careers mailbox as the sender). Wording about something else, a
newsletter or a job alert weighs against it. A job alert (which goes to Explore) is never a
job email.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final, Literal

from climb.mail.domain.confirmations.classify import invites
from climb.mail.domain.updates.events import events_in
from climb.mail.domain.updates.hints import (
    HIRING_SYSTEM_DOMAINS,
    JOB_BOARD_DOMAINS,
    at_domain,
    hiring_mailbox,
    host_of,
)
from climb.mail.domain.updates.parts import role_in

Verdict = Literal["job", "not_job", "unsure"]
OPENING_LINES: Final = 12
JOB_AT: Final = 3  # a total at or above this, with both kinds of evidence, is a job email
_I: Final = re.IGNORECASE

_OWN_APPLICATION: Final = re.compile(
    r"\byour (?:job )?application\b|\byou(?:'ve| have)? applied\b|\byour candidacy\b"
    r"|\byour interview\b|\bthank(?:s| you) for (?:applying|your (?:application|interest in))\b"
    r"|\bapplying (?:to|for)\b|\bwe(?:'ve| have)? (?:received|got) your application\b"
    r"|\btaking the time to appl(?:y|ication)\b|\bhave your application\b",
    _I,
)
_ROLE_LIKE: Final = re.compile(
    r"\b(?:for|as) (?:the|an?) .{2,80}?\b(?:position|role|opening|job|post)\b"
    r"|\bposition of\b|\bthe .{2,60}? role at\b",
    _I,
)
_JOB_WORDS: Final = re.compile(
    r"\b(?:position|role|opening|vacanc(?:y|ies)|candidates?|candidacy|hiring (?:team|manager)"
    r"|recruit\w*|talent (?:acquisition|team)|shortlist\w*|job (?:offer|opening|application)"
    r"|people operations|human resources|\bhr\b)\b",
    _I,
)
_NON_JOB: Final = re.compile(
    r"\b(?:loan|credit card|mortgage|overdraft|visa|passport|rental|tenancy|scholarship"
    r"|insurance|membership|parking|driving licen[cs]e|financial aid|waitlist|bootcamp"
    r"|admission|immigration|residence permit|work permit|citizenship|consulate"
    r"|apartment|landlord|tenant)s?\b(?! (?:officer|analyst|advisor|specialist|manager))"
    r"|\byour (?:order|parcel|package|delivery|refund|invoice|subscription|appointment)\b"
    r"|\bfree trial\b|\bshipping\b|\bclinic\b|\bdental\b",
    _I,
)
_MARKETING: Final = re.compile(
    r"\bwebinars?\b|newsletter|\btips (?:for|from|on)\b|\d+% off|\bdiscounts?\b|limited seats"
    r"|register now|our blog|\bdigest\b|you have won|special offer|exclusive offer"
    r"|\bupskill\b|gift card|mock interview|interview (?:questions|coach|prep)|\bace your\b"
    r"|negotiat(?:e|ing) your offer|free template|template pack|shop now|\benrol(?:l|ment)\b"
    r"|cover letter|\bour founder\b",
    _I,
)
_BULK: Final = re.compile(
    r"\bopenings\b|reply with your (?:resume|cv)|top mnc|walk-?in"
    r"|urgent(?:ly)? (?:hiring|requirement)",
    _I,
)
_PLATFORM_NOTICE: Final = re.compile(
    r"viewed your profile|appeared in \d+ searches|work anniversar|add skills|profile views"
    r"|people (?:like you|also viewed)|update your (?:skills|profile)|complete your profile"
    r"|keep your resume updated|upload a new resume",
    _I,
)
_UNSUBSCRIBE: Final = re.compile(r"\bunsubscribe\b", _I)


def job_context(sender: str, text: str) -> int:
    """What makes it about a job: a title, hiring words, a hiring system or a careers mailbox."""
    points = 0
    role = role_in(text)
    if role is not None:
        points += 2 if len(role.split()) > 1 else 1
    if _JOB_WORDS.search(text):
        points += 1
    host = host_of(sender)
    if at_domain(host, HIRING_SYSTEM_DOMAINS):
        points += 3
    elif at_domain(host, JOB_BOARD_DOMAINS):
        points += 1
    if hiring_mailbox(sender):
        points += 2
    return points


def application_wording(text: str) -> int:
    """How much it reads as being about the person's own application."""
    points = 0
    if _OWN_APPLICATION.search(text):
        points += 1
    if events_in(text):
        points += 1
    if _ROLE_LIKE.search(text):
        points += 1
    return points


def _against(text: str) -> int:
    """Wording about something else, a newsletter, a job alert, a bulk mail-out (weighs against)."""
    points = 0
    if _NON_JOB.search(text):
        points -= 3
    if _MARKETING.search(text) or _PLATFORM_NOTICE.search(text) or _BULK.search(text):
        points -= 4
    elif _UNSUBSCRIBE.search(text):
        points -= 1
    if invites(text):
        points -= 4
    return points


def judge(sender: str, subject: str, lines: Sequence[str]) -> Verdict:
    text = "\n".join([subject, *lines[:OPENING_LINES]])
    context = job_context(sender, text)
    if context < 2:  # too little to call it a job: dropped, not asked about (a shortcut)
        return "not_job"
    wording = application_wording(text)
    total = context + wording + _against(text)
    if total <= 0:
        return "not_job"
    if context >= 2 and wording >= 1 and total >= JOB_AT:
        return "job"
    return "unsure"
