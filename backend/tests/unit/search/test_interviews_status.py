"""007 T016 (Q1): the status column shows the outcome first, then a failed round, then the latest
round, then the job state."""

from __future__ import annotations

from climb.search.domain.interviews import RoundSummary, status_summary


def test_Q1_an_outcome_wins_over_rounds_and_state() -> None:
    rounds = [RoundSummary(1, "cleared"), RoundSummary(2, "failed"), RoundSummary(3, "scheduled")]

    assert status_summary("applied", rounds, "rejected") == ("rejected", None)
    assert status_summary("applied", [], "offer") == ("offer", None)
    assert status_summary("inquired", [RoundSummary(1, "scheduled")], "closed") == ("closed", None)


def test_Q1_no_outcome_leaves_the_earlier_rules_alone() -> None:
    assert status_summary("applied", [], None) == ("applied", None)
    assert status_summary("applied", [RoundSummary(1, "failed")], None) == ("failed", 1)
    assert status_summary("applied", [RoundSummary(1, "cleared")]) == ("cleared", 1)
