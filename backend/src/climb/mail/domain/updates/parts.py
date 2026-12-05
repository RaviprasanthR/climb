"""Company, role and round number from general wording (007 FR-006, research R4). Pure.

No template per site. The role is the phrase that ends in a role noun ("Backend Engineer");
the company is a capitalised name after "to/at/with/from" or in front of a subject separator
("Initech | ..."), then the display name on a hiring-system address ("Initech Hiring Team
<no-reply@greenhouse.io>"), then the sender's own domain. A role is optional; a company is
needed to find the job, and a wrong one finds no job, so the email waits.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from email.utils import parseaddr
from typing import Final

from climb.mail.domain.mime import clean
from climb.mail.domain.updates.hints import HIRING_SYSTEM_DOMAINS, JOB_BOARD_DOMAINS, at_domain

COMPANY_MAX: Final = 120
ROLE_MAX: Final = 200
OPENING_LINES: Final = 12


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# words of a team name, not of the company
SHARED: Final = frozenset(
    {"team", "teams", "careers", "career", "recruiting", "recruitment", "recruiter", "hiring"}
    | {"talent", "acquisition", "hr", "people", "jobs", "notifications", "apply", "no-reply"}
)
FREE_MAIL: Final = frozenset(
    {"gmail", "googlemail", "outlook", "hotmail", "live", "yahoo", "icloud", "me", "proton"}
    | {"protonmail", "aol", "zoho", "gmx", "mailbox"}
)
# registrable domains have a two-part suffix here; "example.invalid" is the reserved test domain
PUBLIC_SUFFIXES: Final = (
    "example.invalid", "co.uk", "org.uk", "com.au", "co.in", "co.jp", "com.sg", "co.nz", "com.br",
)  # fmt: skip

# role nouns that are a job title in any case, and ones that must be capitalised ("Lead", "Agent")
_NOUN_ANY: Final = (
    "engineer|developer|manager|analyst|designer|writer|architect|scientist|specialist"
    "|administrator|consultant|programmer|tester|technician|coordinator|researcher|accountant"
    "|strategist"
)
_NOUN_CAP: Final = (
    "Lead|Agent|Associate|Executive|Intern|Assistant|Editor|Producer|Planner|Advisor|Officer"
    "|Director|Representative"
)
_FILLER: Final = frozenset(
    _words("the a an as for of to at with in on and or about regarding position role job")
    | _words("hiring recruiting apply applied applying application received from by is are be")
    | _words("been you we us our your my this that new open another other next previous")
)
_ROLE: Final = re.compile(
    rf"((?:[A-Za-z0-9][A-Za-z0-9+#./&'-]*\s+){{0,4}}(?:(?i:{_NOUN_ANY})|{_NOUN_CAP}))\b"
    r"(?:\s+(?:I{1,3}|IV|V|\d)\b)?"
)
_NOT_A_ROLE: Final = re.compile(r"^(?:hiring|recruiting|talent|hr|account|project)\b", re.I)
_CAP: Final = r"[A-Z][\w&'+-]*(?:\.[A-Za-z]{2,4})?"
_NAME: Final = rf"{_CAP}(?:\s+(?:&\s+)?{_CAP}){{0,4}}"
_AFTER_WORD: Final = re.compile(
    rf"\b(?:to|at|with|from|interest in|joining|join)\s+(?P<name>{_NAME})(?![\w@-])"
)
_YOUR_APPLICATION: Final = re.compile(rf"\byour (?P<name>{_NAME}) application\b", re.I)
_TEAM: Final = (
    r"(?:Talent Team|Recruiting Team|Hiring Team|Recruiting|Recruitment|Talent Acquisition|Careers"
    r"|HR|People Team|People Operations|Human Resources)"
)
_SIGNED_BY: Final = re.compile(rf"^(?:The\s+)?(?P<name>{_NAME})\s+{_TEAM}\s*$", re.M)
_SIGNED_TEAM_FIRST: Final = re.compile(rf"^{_TEAM},?\s+(?P<name>{_NAME})\s*$", re.M)
_SEPARATOR: Final = r"[|:–—-]"  # noqa: RUF001 (a dash is a dash in a subject)
_PREFIX: Final = re.compile(rf"^(?:Re:\s*|Fwd?:\s*)?(?P<name>{_NAME})\s*{_SEPARATOR}\s")
_SUFFIX: Final = re.compile(rf"\s{_SEPARATOR}\s*(?P<name>{_NAME})\s*$")
# capitalised words that begin ordinary sentences and subjects: never the start of a company
GENERIC_START: Final = frozenset(
    _words("the our your this that these those we you please thank thanks hello dear hi regards")
    | _words("application update interview invitation next congratulations great good sorry")
    | _words("decision regarding about an a re fwd reminder calendar video onsite meet moving")
    | _words("complete confirmation offer job role hiring welcome confirming assignment")
    | _words("aptitude technical take-home skills coding online it there here today tomorrow")
    | _words("monday tuesday wednesday thursday friday saturday sunday january february")
    | _words("march april may june july august september october november december jane")
    | _words("jan feb mar apr jun jul aug sep sept oct nov dec mon tue wed thu fri sat sun")
)
_ROUND: Final = re.compile(
    r"\bround\s+(?P<n1>\d)\b|\b(?P<n2>\d)(?:st|nd|rd|th)\s+round\b|\bR(?P<n3>\d)\b"
    r"|\b(?P<word>first|second|third|fourth|fifth)\s+(?:interview\s+)?round\b",
    re.IGNORECASE,
)
_ORDINAL: Final = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


@dataclass(frozen=True, slots=True)
class Parts:
    company: str | None
    role: str | None
    round_number: int | None


def _strip_shared(name: str) -> str:
    words = name.split()
    while words and words[-1].lower().strip(".,") in SHARED:
        words.pop()
    while words and words[0].lower().strip(".,") in SHARED:
        words.pop(0)
    return " ".join(words)


def role_in(text: str) -> str | None:
    """The first job title in the text, without the filler words before it."""
    for match in _ROLE.finditer(text):
        words = match.group(1).split()
        for index in range(len(words) - 1, -1, -1):  # the title starts after the last filler word
            if words[index].lower() in _FILLER:
                words = words[index + 1 :]
                break
        role = " ".join(words).strip(" .,:;|-")
        if role and (len(role.split()) > 1 or role[:1].isupper()) and not _NOT_A_ROLE.match(role):
            return role
    return None


def _company_from(name: str) -> str | None:
    """A company name from a capitalised phrase, or ``None`` when it is a title or plain words."""
    if not name.split() or name.split()[0].lower() in GENERIC_START:
        return None
    if name.split()[-1].lower() == "application":  # "Indeed Application: Role" is a label
        return None
    name = _strip_shared(name).rstrip(".,")
    if not name or _ROLE.fullmatch(name):
        return None
    return name


def _display_name_company(sender: str) -> str | None:
    """The company in the display name of a hiring-system address, or of one a board sends for it
    ("Initech via Wellfound"); a board's own name is not the company."""
    name, address = parseaddr(sender)
    host = address.lower().rsplit("@", 1)[-1]
    on_system = at_domain(host, HIRING_SYSTEM_DOMAINS)
    if not name or not (on_system or at_domain(host, JOB_BOARD_DOMAINS)):
        return None
    if not on_system and not re.search(r"\svia\s", name, re.IGNORECASE):
        return None
    name = re.split(r"\svia\s", name, maxsplit=1, flags=re.IGNORECASE)[0]
    name = re.sub(r"^(?:hiring|recruiting|talent)\s+team\s+at\s+", "", name, flags=re.IGNORECASE)
    name = _strip_shared(clean(name))
    return name if name and name.split()[0].lower() not in GENERIC_START else None


def _domain_company(sender: str) -> str | None:
    """The sender's own domain as a name ("talent@initech-labs.com" gives "Initech Labs")."""
    host = parseaddr(sender)[1].lower().rsplit("@", 1)[-1]
    if not host or at_domain(host, (*HIRING_SYSTEM_DOMAINS, *JOB_BOARD_DOMAINS)):
        return None
    for suffix in PUBLIC_SUFFIXES:
        if host.endswith("." + suffix):
            host = host[: -len(suffix) - 1]
            break
    else:
        host = host.rsplit(".", 1)[0]
    label = host.rsplit(".", 1)[-1]
    if not label or label in FREE_MAIL:
        return None
    return " ".join(word.capitalize() for word in re.split(r"[-_]", label) if word)


def round_in(text: str) -> int | None:
    """The highest round the text names ("round 2", "third round", "R3"); "final" is no number."""
    found: list[int] = []
    for match in _ROUND.finditer(text):
        word = match.group("word")
        digit = match.group("n1") or match.group("n2") or match.group("n3")
        number = _ORDINAL[word.lower()] if word else int(digit)
        if 1 <= number <= 9:
            found.append(number)
    return max(found) if found else None


def _company_in(text: str, shapes: Sequence[re.Pattern[str]]) -> str | None:
    for shape in shapes:
        for match in shape.finditer(text):
            company = _company_from(match.group("name"))
            if company:
                return company
    return None


def read_parts(sender: str, subject: str, lines: Sequence[str]) -> Parts:
    body = "\n".join(clean(line) for line in lines[:OPENING_LINES])
    subject = clean(subject)
    company = (
        _company_in(subject, (_AFTER_WORD, _YOUR_APPLICATION, _PREFIX, _SUFFIX))
        or _company_in(body, (_AFTER_WORD, _YOUR_APPLICATION))
        or _company_in(body, (_SIGNED_BY, _SIGNED_TEAM_FIRST))
        or _display_name_company(sender)
        or _domain_company(sender)
    )
    role = role_in(subject) or role_in(body)
    if role and company and role.lower().startswith(company.lower() + " "):
        role = role[len(company) + 1 :]  # "Initech Backend Engineer": the company is not the role
    return Parts(
        company[:COMPANY_MAX] if company else None,
        role[:ROLE_MAX] if role else None,
        round_in(f"{subject}\n{body}"),
    )
