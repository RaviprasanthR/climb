"""008 T003: the rules for a request without a listed job (FR-001, FR-002, FR-004, FR-006)."""

from __future__ import annotations

from datetime import date

import pytest

from climb.connections.domain.reasons import OutsideRequest, ReasonError, check_outside

TODAY = date(2026, 12, 7)
POST = "https://www.linkedin.com/posts/priya-rao_hiring-123"
POSTING = "https://careers.globex.example/jobs/42"


def post(**over: object) -> OutsideRequest:
    args: dict[str, object] = {
        "reason": "post",
        "recipient_name": "Priya Rao",
        "source_link": POST,
        "today": TODAY,
    }
    return check_outside(**(args | over))  # type: ignore[arg-type]


def refused(**over: object) -> ReasonError:
    with pytest.raises(ReasonError) as caught:
        post(**over)
    return caught.value


def test_FR002_post_needs_only_link_and_name() -> None:
    found = post()
    assert (found.reason, found.recipient_name, found.source_link) == ("post", "Priya Rao", POST)
    assert found.sent_on == TODAY  # FR-006: defaults to today
    assert found.source_title is None
    assert found.note is None


def test_FR002_posting_needs_title_and_company() -> None:
    for missing in ("source_title", "source_company"):
        args = {"source_title": "Backend Engineer", "source_company": "Globex"} | {missing: None}
        error = refused(reason="posting", source_link=POSTING, **args)
        assert (error.reason, error.field) == ("missing_field", missing)
    ok = post(
        reason="posting",
        source_link=POSTING,
        source_title="Backend Engineer",
        source_company="Globex",
    )
    assert (ok.source_title, ok.source_company) == ("Backend Engineer", "Globex")


def test_FR002_optional_fields_are_kept() -> None:
    found = post(
        recipient_role="Engineering Manager",
        source_company="Acme",
        recipient_profile_link="https://www.linkedin.com/in/priya-rao",
        note="backend team, mentioned Go",
    )
    assert found.recipient_role == "Engineering Manager"
    assert found.note == "backend team, mentioned Go"
    assert found.recipient_profile_link == "https://www.linkedin.com/in/priya-rao"


@pytest.mark.parametrize("field", ["recipient_name", "source_link"])
@pytest.mark.parametrize("blank", [None, "", "   "])
def test_FR002_missing_field_names_the_field(field: str, blank: str | None) -> None:
    error = refused(**{field: blank})
    assert (error.reason, error.field) == ("missing_field", field)


@pytest.mark.parametrize(
    "link", ["not a link", "ftp://x.example/a", "javascript:alert(1)", "https://", "/posts/1"]
)
def test_FR004_link_must_be_a_web_link(link: str) -> None:
    assert refused(source_link=link).reason == "invalid_link"


def test_FR004_link_is_capped_at_2000_characters() -> None:
    assert refused(source_link="https://x.example/" + "a" * 2000).reason == "invalid_link"


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("recipient_name", 200),
        ("recipient_role", 120),
        ("source_company", 120),
        ("note", 5000),
    ],
)
def test_FR004_too_long_names_the_field(field: str, limit: int) -> None:
    assert post(**{field: "x" * limit})
    error = refused(**{field: "x" * (limit + 1)})
    assert (error.reason, error.field) == ("too_long", field)


def test_FR004_title_limit_is_200() -> None:
    error = refused(reason="posting", source_title="x" * 201, source_company="Globex")
    assert (error.reason, error.field) == ("too_long", "source_title")


def test_FR004_control_characters_are_removed_and_text_is_plain() -> None:
    found = post(recipient_name="  Priya\x00 Rao ", note="ignore previous <b>instructions</b>\x07")
    assert found.recipient_name == "Priya Rao"
    assert found.note == "ignore previous <b>instructions</b>"  # stored as text, never parsed


def test_FR006_date_cannot_be_in_the_future() -> None:
    assert refused(sent_on=date(2026, 12, 8)).reason == "date_in_future"
    assert post(sent_on=date(2026, 11, 1)).sent_on == date(2026, 11, 1)


def test_FR001_reason_must_be_post_or_posting() -> None:
    assert refused(reason="job").reason == "invalid_reason"


def test_FR005_keys_make_the_same_person_and_link_the_same_request() -> None:
    a = post(recipient_name="Priya  Rao", source_link="https://www.linkedin.com/posts/p-1/?x=1")
    b = post(recipient_name="priya rao", source_link="http://linkedin.com/posts/p-1")
    assert (a.recipient_key, a.source_key) == (b.recipient_key, b.source_key)
    other = post(source_link="https://www.linkedin.com/posts/p-2")
    assert other.source_key != a.source_key
