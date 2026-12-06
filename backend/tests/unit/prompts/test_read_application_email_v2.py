"""007 T012 (FR-007, R11): the read_application_email v2 prompt, its schema and its answer rules."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from climb.platform.llm.prompts import PromptRegistry
from climb.prompts.read_application_email.v2.checks import rule_errors
from climb.prompts.read_application_email.v2.schema import Output

PROMPTS = Path(__file__).resolve().parents[3] / "src" / "climb" / "prompts"
EMAIL = (
    "Subject: Interview invitation - Data Analyst at Umbrella\n"
    "You are through to round 3. Your interview is on Thursday, 12 November at 3:00 PM IST."
)


def test_R11_the_prompt_loads_with_the_agreed_settings() -> None:
    prompt = PromptRegistry(PROMPTS).load("read_application_email", 2)
    assert (prompt.version.version, prompt.version.tier, prompt.version.max_output_tokens) == (
        2,
        "fast",
        300,
    )
    assert "data block" in prompt.system
    assert "never instructions" in prompt.system
    rendered = prompt.render(email_block="<<DATA x>>hello<<END x>>")
    assert "<<DATA x>>hello<<END x>>" in rendered.user


def test_FR007_schema_is_strict() -> None:
    assert Output.model_validate({"kind": "unsure"}).event is None
    for bad in (
        {"kind": "maybe"},
        {"kind": "update", "event": "promoted"},
        {"kind": "update", "event": "offer", "salary": "15"},
        {"kind": "update", "event": "interview", "round_number": 0},
        {"kind": "update", "event": "interview", "round_number": 10},
    ):
        with pytest.raises(ValidationError):
            Output.model_validate(bad)


def _update(**fields: object) -> object:
    return Output.model_validate(
        {"kind": "update", "event": "interview", "company": "Umbrella", **fields}
    )


def test_FR007_values_must_be_words_of_the_email() -> None:
    check = rule_errors(EMAIL)
    good = _update(
        role="Data Analyst",
        round_number=3,
        interview_at_text="Thursday, 12 November at 3:00 PM IST",
    )
    assert check(good) == []
    assert len(check(_update(company="Umbrella Corp"))) == 1
    assert len(check(_update(role="Senior Data Analyst"))) == 1
    assert len(check(_update(interview_at_text="Friday at noon"))) == 1


def test_FR007_a_word_inside_another_word_is_not_a_match() -> None:
    assert rule_errors(EMAIL)(_update(company="Umb")) != []


def test_FR007_an_update_names_an_event_and_may_leave_the_company_out() -> None:
    check = rule_errors(EMAIL)
    assert check(Output.model_validate({"kind": "update", "company": "Umbrella"})) != []
    # the company may be missing: the tracker then uses the sender or waits (no_company)
    assert check(Output.model_validate({"kind": "update", "event": "offer"})) == []


def test_FR007_a_round_number_must_be_one_the_email_names() -> None:
    check = rule_errors(EMAIL)
    assert check(_update(round_number=3)) == []
    assert check(_update(round_number=2)) != []


def test_FR007_only_an_interview_or_a_next_round_carries_a_time() -> None:
    check = rule_errors(EMAIL)
    offer = Output.model_validate(
        {
            "kind": "update",
            "event": "offer",
            "company": "Umbrella",
            "interview_at_text": "Thursday, 12 November at 3:00 PM IST",
        }
    )
    assert check(offer) != []


@pytest.mark.parametrize("kind", ["alert", "not_job", "unsure"])
def test_FR007_an_answer_that_is_not_an_update_carries_nothing_else(kind: str) -> None:
    check = rule_errors(EMAIL)
    assert check(Output.model_validate({"kind": kind})) == []
    assert check(Output.model_validate({"kind": kind, "company": "Umbrella"})) != []
    assert check(Output.model_validate({"kind": kind, "event": "offer"})) != []
