"""Business checks for ``read_application_email`` v2 that the schema cannot express (007 R11).

``rule_errors(email_text)`` builds the ``TaskSpec.rules`` callable: an update must name an event,
every value must be words of the email, a round number must be one the email names,
and only an interview or a next round carries a time.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from climb.mail.domain.updates.parts import round_in

TIMED = ("interview", "round_cleared")


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def rule_errors(email_text: str) -> Callable[[Any], list[str]]:
    padded = f" {_words(email_text)} "

    def check(output: Any) -> list[str]:
        errors: list[str] = []
        others = (output.event, output.company, output.role, output.round_number)
        if output.kind != "update":
            if any(v is not None for v in (*others, output.interview_at_text)):
                errors.append("For an alert, not_job or unsure, leave the other fields out.")
            return errors
        if output.event is None:
            errors.append("An update must say which event it is.")
        for name in ("company", "role", "interview_at_text"):
            value = getattr(output, name)
            if value and f" {_words(value)} " not in padded:
                errors.append(f"The {name} {value!r} is not written in the email; use its words.")
        if output.round_number is not None and round_in(email_text) != output.round_number:
            errors.append("Give a round number only when the email names that round.")
        if output.interview_at_text and output.event not in TIMED:
            errors.append("Give a time only for an interview or a next round.")
        return errors

    return check
