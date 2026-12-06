"""The ``application_updates`` eval (feature 007, SC-001 with the AI, SC-005): the AI reading
application emails the rules cannot place, through the same prompt, checks and cut the mail check
uses, and the rules and the AI together over the whole synthetic corpus.

* **Hard cases** (60, ``hard.py``) go straight to the AI: at least 95% of the application emails
  get the right event, and no look-alike is answered ``update``;
* **Whole corpus**: the rules read every email first, the AI reads only what they cannot place, and
  at least 98% of all the emails end right (an application email with its event, a look-alike not
  read as a job update). An email that states no company ends right when the answer is ``unsure``:
  it cannot be placed, so it waits.

Synthetic emails only (Jane Doe, made-up companies, ``example.invalid``). The report holds counts
and case ids, never email text.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Final

from tests.fixtures.application_emails import Case, load_all

import climb.prompts as climb_prompts
from climb.mail.domain.mime import flatten_message
from climb.mail.domain.updates.read import ReadUpdate, read_update
from climb.mail.workflow.ai_read import ask_update_ai
from climb.platform.llm.infra.calls_repo import LlmCallRecord
from climb.platform.llm.port import LlmPort
from climb.platform.llm.prompts import PromptRegistry
from evals.application_updates.hard import HARD_IDS

HARD_RIGHT_MIN: Final = 0.95
CORPUS_RIGHT_MIN: Final = 0.98


def lines_of(case: Case) -> list[str]:
    return [line.text for line in flatten_message(case.raw()).lines]


def read_rules(case: Case) -> ReadUpdate:
    return read_update(case.sender, case.subject, lines_of(case), parsedate_to_datetime(case.date))


def needs_ai(read: ReadUpdate) -> bool:
    """The rules could not place it: they are unsure, or they found no event."""
    return read.kind == "unsure" or (read.kind == "update" and read.event is None)


def is_right(case: Case, got: ReadUpdate) -> bool:
    if case.group == "lookalike":
        return got.kind != "update"
    if case.expected.get("no_company"):
        return got.kind == "unsure" or (
            got.kind == "update" and got.event == case.expected["event"]
        )
    return got.kind == "update" and got.event == case.expected["event"]


def hard_cases() -> list[Case]:
    by_id = {c.id: c for c in load_all()}
    return [by_id[i] for i in HARD_IDS]


@dataclass
class UpdatesReport:
    tier: str
    model: str
    hard_right: int = 0
    hard_applications: int = 0
    look_alikes_read_as_updates: int = 0
    look_alikes: int = 0
    corpus_right: int = 0
    corpus_total: int = 0
    ai_calls_in_corpus: int = 0
    wrong: list[str] = field(default_factory=list)

    @property
    def hard_rate(self) -> float:
        return self.hard_right / self.hard_applications if self.hard_applications else 0.0

    @property
    def corpus_rate(self) -> float:
        return self.corpus_right / self.corpus_total if self.corpus_total else 0.0

    @property
    def passes(self) -> bool:
        return (
            self.hard_rate >= HARD_RIGHT_MIN
            and self.look_alikes_read_as_updates == 0
            and self.corpus_rate >= CORPUS_RIGHT_MIN
        )


async def _ignore(_call: LlmCallRecord) -> None:
    return None


async def evaluate(llm: LlmPort, *, tier: str, model: str) -> UpdatesReport:
    prompts = PromptRegistry(Path(climb_prompts.__file__).parent)
    report = UpdatesReport(tier, model)

    async def ask(case: Case) -> ReadUpdate:
        return await ask_update_ai(
            llm,
            _ignore,
            prompts,
            case.subject,
            lines_of(case),
            parsedate_to_datetime(case.date),
            tier=tier,
        )

    for case in hard_cases():
        got = await ask(case)
        if case.group == "lookalike":
            report.look_alikes += 1
            if got.kind == "update":
                report.look_alikes_read_as_updates += 1
                report.wrong.append(f"hard {case.id}: a look-alike answered update")
            continue
        report.hard_applications += 1
        if is_right(case, got):
            report.hard_right += 1
        else:
            report.wrong.append(f"hard {case.id}: {got.kind}/{got.event}")

    for case in load_all():
        got = read_rules(case)
        if needs_ai(got):
            report.ai_calls_in_corpus += 1
            got = await ask(case)
        report.corpus_total += 1
        if is_right(case, got):
            report.corpus_right += 1
        else:
            report.wrong.append(f"corpus {case.id}: {got.kind}/{got.event}")
    return report


def render_report(reports: Sequence[UpdatesReport], *, day: str) -> str:
    lines = [f"# application_updates eval, {day}", "", "Synthetic emails only (007 SC-001).", ""]
    lines += [
        "| Tier (model) | Hard cases | Look-alikes as updates | Whole corpus | AI calls | Pass |",
        "|---|---|---|---|---|---|",
    ]
    for r in reports:
        lines.append(
            f"| {r.tier} ({r.model}) | {r.hard_right}/{r.hard_applications} "
            f"| {r.look_alikes_read_as_updates}/{r.look_alikes} "
            f"| {r.corpus_right}/{r.corpus_total} | {r.ai_calls_in_corpus} "
            f"| {'pass' if r.passes else 'FAIL'} |"
        )
    for r in reports:
        lines += ["", f"## {r.tier} ({r.model})", *(f"- Wrong: {w}" for w in r.wrong)]
    return "\n".join(lines) + "\n"
