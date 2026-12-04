"""007 T011 (SC-001, SC-005, SC-006): the rule-based reader scored on the synthetic corpus.

No AI is involved: ``read_update`` is the rules alone. The corpus is invented (no real email), and
it was written by the same hand as the rules, so the scores here show the rules read the formats
they were built for; the AI eval (T013) and the person's own inbox are the harder tests.
"""

from __future__ import annotations

import collections
from email.utils import parsedate_to_datetime

import pytest
from tests.fixtures.application_emails import Case, load_applications, load_lookalikes

from climb.mail.domain.mime import flatten_message
from climb.mail.domain.updates.read import ReadUpdate, read_update

TIMED = {"interview", "round_cleared"}


def read(case: Case) -> ReadUpdate:
    flat = flatten_message(case.raw())
    return read_update(
        case.sender,
        case.subject,
        [line.text for line in flat.lines],
        parsedate_to_datetime(case.date),
    )


@pytest.fixture(scope="module")
def applications() -> list[tuple[Case, ReadUpdate]]:
    return [(c, read(c)) for c in load_applications() if not c.extras.get("needs_ai")]


@pytest.fixture(scope="module")
def lookalikes() -> list[tuple[Case, ReadUpdate]]:
    return [(c, read(c)) for c in load_lookalikes()]


def _right_event(case: Case, got: ReadUpdate) -> bool:
    return got.kind == "update" and got.event == case.expected["event"]


def test_SC001_at_least_95_percent_of_application_emails_get_the_right_event_without_the_ai(
    applications: list[tuple[Case, ReadUpdate]], lookalikes: list[tuple[Case, ReadUpdate]]
) -> None:
    right = sum(_right_event(c, r) for c, r in applications)
    by_event: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])  # [right, total]
    by_system: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for case, got in applications:
        for table, key in ((by_event, case.expected["event"]), (by_system, case.system)):
            table[key][1] += 1
            table[key][0] += _right_event(case, got)
    predicted: collections.Counter[str] = collections.Counter(
        r.event for _, r in [*applications, *lookalikes] if r.event
    )
    true_positive = collections.Counter(
        c.expected["event"] for c, r in applications if _right_event(c, r)
    )
    print(f"\nevents right: {right}/{len(applications)}")
    for event, (ok, total) in sorted(by_event.items()):
        print(
            f"  {event:14} recall {ok}/{total}  precision {true_positive[event]}/{predicted[event]}"
        )
    for system, (ok, total) in sorted(by_system.items()):
        print(f"  system {system:16} {ok}/{total}")

    assert right / len(applications) >= 0.95
    assert len(by_system) >= 20


def test_SC001_no_event_is_predicted_that_is_wrong_more_than_one_time_in_a_hundred(
    applications: list[tuple[Case, ReadUpdate]], lookalikes: list[tuple[Case, ReadUpdate]]
) -> None:
    confident = [(c, r) for c, r in [*applications, *lookalikes] if r.kind == "update"]
    wrong = [c.id for c, r in confident if c.group == "lookalike" or r.event != c.expected["event"]]
    assert len(wrong) / len(confident) <= 0.01, wrong


def test_SC005_at_least_99_percent_of_lookalikes_are_dropped_or_alerts(
    lookalikes: list[tuple[Case, ReadUpdate]],
) -> None:
    placed = [c.id for c, r in lookalikes if r.kind in {"update", "unsure"}]
    assert len(lookalikes) >= 100
    assert len(placed) / len(lookalikes) <= 0.01, placed


def test_SC005_job_alerts_are_alerts_and_never_dropped_silently_as_updates(
    lookalikes: list[tuple[Case, ReadUpdate]],
) -> None:
    alerts = [(c, r) for c, r in lookalikes if c.expected["kind"] == "alert"]
    assert alerts
    assert all(r.kind in {"alert", "not_job"} and r.event is None for _, r in alerts)


def test_SC006_the_same_site_in_three_layouts_is_read_in_all_three() -> None:
    for event in ("applied", "rejected"):
        cases = [
            c
            for c in load_applications()
            if c.extras.get("layout") and c.expected["event"] == event
        ]
        assert len(cases) == 3
        for case in cases:
            got = read(case)
            assert (got.kind, got.event) == ("update", event), case.id
            assert (got.company, got.role) == (case.expected["company"], case.expected["role"])


def test_FR006_company_role_and_time_are_read_from_the_wording(
    applications: list[tuple[Case, ReadUpdate]],
) -> None:
    stated = [(c, r) for c, r in applications if r.kind == "update"]
    company_ok = sum(r.company == c.expected["company"] for c, r in stated)
    role_ok = sum(r.role == c.expected["role"] for c, r in stated)
    timed = [(c, r) for c, r in stated if c.expected["event"] in TIMED]
    time_ok = sum(
        (r.interview_at.isoformat() if r.interview_at else None) == c.expected.get("interview_at")
        for c, r in timed
    )
    print(
        f"\ncompany {company_ok}/{len(stated)} role {role_ok}/{len(stated)}"
        f" time {time_ok}/{len(timed)}"
    )
    assert company_ok / len(stated) >= 0.97
    assert role_ok / len(stated) >= 0.97
    assert time_ok / len(timed) >= 0.95


def test_FR006_the_round_number_is_read_where_the_email_names_one(
    applications: list[tuple[Case, ReadUpdate]],
) -> None:
    named = [(c, r) for c, r in applications if c.expected.get("round_number")]
    assert named
    assert all(r.round_number == c.expected["round_number"] for c, r in named)


def test_FR007_wording_the_rules_do_not_know_is_never_read_as_a_wrong_event() -> None:
    foreign = [c for c in load_applications() if c.extras.get("needs_ai")]
    assert foreign
    for case in foreign:
        got = read(case)
        assert got.kind != "update", (case.id, got)  # unsure or dropped: the AI step decides


def test_FR008_no_personal_detail_reaches_the_read_result(
    applications: list[tuple[Case, ReadUpdate]],
) -> None:
    for case, got in applications:
        if case.extras.get("personal"):
            fields = " ".join(str(v) for v in (got.company, got.role, got.event))
            assert "Jane" not in fields
            assert "example.invalid" not in fields
            assert "+91" not in fields
