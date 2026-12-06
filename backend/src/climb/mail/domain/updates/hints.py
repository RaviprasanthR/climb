"""Sender hints shared by the gate and the parts reader (007 R2, R4). Pure.

Hints only: nothing requires them, and a sender that is on no list is still read by wording.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from email.utils import parseaddr
from typing import Final

# Hiring systems send nothing but applicant mail, so their domain is a strong hint. Job boards
# also send alerts and marketing, so theirs is a weak one.
HIRING_SYSTEM_DOMAINS: Final = (
    "greenhouse.io", "greenhouse-mail.io", "lever.co", "ashbyhq.com", "myworkday.com",
    "workday.com", "icims.com", "smartrecruiters.com", "workablemail.com", "jobvite.com",
    "bamboohr.com", "recruitee.com", "teamtailor.com", "personio.de", "successfactors.com",
    "taleo.net", "oraclecloud.com", "breezy.hr", "jazzhr.com", "zohorecruit.com",
    "freshteam.com", "darwinbox.in", "keka.com",
)  # fmt: skip
JOB_BOARD_DOMAINS: Final = ("linkedin.com", "naukri.com", "wellfound.com", "indeed.com")

# the address or display name of a company's own hiring mailbox: careers@, talent@, hr@ ...
_HIRING_MAILBOX: Final = re.compile(
    r"^(?:hr|jobs?|careers?|talent|talentacquisition|recruit\w*|hiring|people|peopleops"
    r"|candidates?)(?:[-_.].*)?$",
    re.IGNORECASE,
)
_HIRING_NAME: Final = re.compile(
    r"\b(?:careers|recruit\w*|talent|hiring|hr|human resources|people (?:ops|operations|team))\b",
    re.IGNORECASE,
)


def host_of(sender: str) -> str:
    address = parseaddr(sender)[1].lower()
    return address.rsplit("@", 1)[-1] if "@" in address else ""


def at_domain(host: str, domains: Sequence[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def hiring_mailbox(sender: str) -> bool:
    """True for a company's own hiring address or display name ("careers@…", "Initech Careers")."""
    name, address = parseaddr(sender)
    local = address.lower().split("@", 1)[0]
    return bool(_HIRING_MAILBOX.match(local) or _HIRING_NAME.search(name))
