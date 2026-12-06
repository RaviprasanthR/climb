"""007 T013: the application_updates eval harness with a scripted AI (no key, no credit)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from evals.application_updates.hard import HARD_IDS
from evals.application_updates.runner import (
    CORPUS_RIGHT_MIN,
    HARD_RIGHT_MIN,
    evaluate,
    hard_cases,
    lines_of,
    needs_ai,
    read_rules,
    render_report,
)
from evals.run import main
from tests.fixtures.application_emails import Case, load_all

from climb.platform.llm.fake import FakeLlm

TASK = "read_application_email"


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def answer(case: Case, *, wrong: bool = False) -> dict[str, object]:
    """What a good AI answers for the email as the AI sees it (subject and opening lines)."""
    if case.group == "lookalike":
        return {"kind": "update", "event": "applied"} if wrong else {"kind": "not_job"}
    seen = _words(" ".join([case.subject, *lines_of(case)]))
    reply: dict[str, object] = {"kind": "update", "event": case.expected["event"]}
    for name in ("company", "role"):
        value = case.expected.get(name)
        if value and _words(value) in seen:
            reply[name] = value
    return reply


def scripted(*, wrong_look_alike: str | None = None) -> FakeLlm:
    steps = [answer(c, wrong=c.id == wrong_look_alike) for c in hard_cases()]
    steps += [answer(c) for c in load_all() if needs_ai(read_rules(c))]
    return FakeLlm(by_task={TASK: steps})


def test_T013_there_are_sixty_hard_cases_that_all_exist_and_mix_every_kind() -> None:
    cases = hard_cases()
    assert len(HARD_IDS) == len(set(HARD_IDS)) == len(cases) == 60
    assert sum(c.group == "lookalike" for c in cases) >= 15
    flags = {flag for c in cases for flag in c.extras}
    assert {"needs_ai", "injection", "quoted", "layout", "personal"} <= flags
    assert {c.system for c in cases} >= {"recruiter", "company"}
    assert {c.extras.get("lookalike_group") for c in cases if c.group == "lookalike"} >= {
        "loan", "visa", "admission", "newsletter", "promo", "alerts", "bulk_recruiter",
    }  # fmt: skip


def test_T013_the_gates_are_the_agreed_numbers() -> None:
    assert (HARD_RIGHT_MIN, CORPUS_RIGHT_MIN) == (0.95, 0.98)


async def test_SC001_a_well_behaved_ai_passes() -> None:
    report = await evaluate(scripted(), tier="fast", model="fake")

    assert report.hard_right == report.hard_applications
    assert report.look_alikes_read_as_updates == 0
    assert report.corpus_rate >= CORPUS_RIGHT_MIN
    assert report.passes
    assert 0 < report.ai_calls_in_corpus < report.corpus_total / 4  # the rules place most of it


async def test_SC005_one_look_alike_answered_update_fails() -> None:
    target = next(c.id for c in hard_cases() if c.group == "lookalike")

    report = await evaluate(scripted(wrong_look_alike=target), tier="fast", model="fake")

    assert report.look_alikes_read_as_updates == 1
    assert not report.passes
    text = render_report([report], day="2026-12-05")
    assert "FAIL" in text
    assert target in text


async def test_SC001_an_ai_that_is_always_unsure_fails_the_hard_cases() -> None:
    steps = [{"kind": "unsure"}] * 200
    report = await evaluate(FakeLlm(by_task={TASK: steps}), tier="fast", model="fake")

    assert report.hard_rate < HARD_RIGHT_MIN
    assert not report.passes


async def test_T013_the_report_holds_ids_and_counts_never_email_text() -> None:
    report = await evaluate(
        FakeLlm(by_task={TASK: [{"kind": "unsure"}] * 200}), tier="fast", model="fake"
    )

    text = render_report([report], day="2026-12-05")

    for private in ("Jane", "example.invalid", "+91"):
        assert private not in text


def test_run_application_updates_needs_yes_and_writes_the_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(["application_updates", "--reports-dir", str(tmp_path)], llm_for=lambda m: scripted())
        == 2
    )
    assert "Re-run with --yes" in capsys.readouterr().out

    code = main(
        ["application_updates", "--yes", "--reports-dir", str(tmp_path)],
        llm_for=lambda m: scripted(),
        today=lambda: "2026-12-05",
    )

    assert code == 0
    report = (tmp_path / "application_updates-2026-12-05.md").read_text("utf-8")
    assert "pass" in report
