"""Output schema for ``read_application_email`` v2 (feature 007, research R11)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


class ReadApplicationEmailOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["update", "alert", "not_job", "unsure"]
    event: Event | None = None
    company: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    role: Annotated[str, StringConstraints(min_length=1, max_length=200)] | None = None
    round_number: Annotated[int, Field(ge=1, le=9)] | None = None
    interview_at_text: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None


# The prompt registry loads the model named ``Output``.
Output = ReadApplicationEmailOutput
