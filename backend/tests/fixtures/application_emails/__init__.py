"""The synthetic corpus of application emails (007 T003): loader and raw-email builder.

One YAML file per case under ``applications/`` (emails about the person's own applications),
``lookalikes/`` (emails that use hiring words but are not about one, and job alerts), and one file
per application under ``multi/`` (several emails of one application). Everything is invented:
Jane Doe, fictional companies, ``example.invalid`` hosts, and hiring-system hostnames with
synthetic local parts. See README.md for the schema and the date conventions.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent
PERSON = "Jane Doe <jane.doe@example.invalid>"


@dataclass(frozen=True, slots=True)
class Case:
    id: str
    group: str  # application | lookalike | multi
    system: str
    sender: str
    subject: str
    date: str
    message_id: str
    format: str  # text | html
    body: str
    expected: dict[str, Any]
    extras: dict[str, Any] = field(default_factory=dict)  # personal, quoted, hidden, needs_ai, ...

    @property
    def account(self) -> str:
        return str(self.extras.get("account", "job_search"))

    def html(self) -> str:
        paragraphs = [
            "<p>" + "<br>".join(html.escape(line) for line in block.split("\n")) + "</p>"
            for block in self.body.split("\n\n")
        ]
        hidden = self.extras.get("hidden")
        if hidden:
            paragraphs.append(f'<div style="display:none">{html.escape(str(hidden))}</div>')
        return "<html><body>" + "".join(paragraphs) + "</body></html>"

    def raw(self) -> bytes:
        """The email as Gmail would hand it over (RFC 822), in the format the case names."""
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = PERSON
        message["Subject"] = self.subject
        message["Date"] = self.date
        message["Message-ID"] = self.message_id
        message.set_content(self.body)
        if self.format == "html":
            message.add_alternative(self.html(), subtype="html")
        return message.as_bytes()


@dataclass(frozen=True, slots=True)
class Application:
    """Several emails of one application, in the order they were sent."""

    id: str
    company: str
    role: str
    job: dict[str, str]
    emails: list[Case]
    final: dict[str, Any]


_CASE_KEYS = {
    "id", "group", "system", "sender", "subject", "date", "message_id", "format", "body", "expected"
}  # fmt: skip


def _case(data: dict[str, Any], group: str | None = None) -> Case:
    extras = {k: v for k, v in data.items() if k not in _CASE_KEYS}
    return Case(
        id=data["id"],
        group=group or data["group"],
        system=data["system"],
        sender=data["sender"],
        subject=data["subject"],
        date=data["date"],
        message_id=data["message_id"],
        format=data["format"],
        body=data["body"],
        expected=data["expected"],
        extras=extras,
    )


def _read(folder: str) -> list[dict[str, Any]]:
    paths = sorted((ROOT / folder).glob("*.yaml"))
    return [yaml.safe_load(p.read_text("utf-8")) for p in paths]


def load_applications() -> list[Case]:
    return [_case(d) for d in _read("applications")]


def load_lookalikes() -> list[Case]:
    return [_case(d) for d in _read("lookalikes")]


def load_multi() -> list[Application]:
    apps = []
    for data in _read("multi"):
        emails = [_case({**e, "group": "multi"}) for e in data["emails"]]
        apps.append(
            Application(
                id=data["id"],
                company=data["company"],
                role=data["role"],
                job=data["job"],
                emails=emails,
                final=data["final"],
            )
        )
    return apps


def load_all() -> list[Case]:
    """Every single-email case: application emails first, then look-alikes."""
    return [*load_applications(), *load_lookalikes()]
