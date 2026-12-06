"""T029 (007 R10): the subject shape a correction is remembered by."""

from __future__ import annotations

from climb.mail.domain.updates.shape import subject_shape


def test_digits_become_hash_and_case_folds() -> None:
    assert subject_shape("Interview 2 of 3 on 14 Dec", None, None) == "interview # of # on # dec"


def test_company_and_role_are_replaced() -> None:
    shape = subject_shape("Update from Acme: Senior Engineer", "Acme", "Senior Engineer")
    assert shape == "update from <company>: <role>"


def test_two_companies_share_one_shape() -> None:
    a = subject_shape("Your application to Acme", "Acme", None)
    b = subject_shape("Your application to Globex", "Globex", None)
    assert a == b == "your application to <company>"


def test_reply_marks_and_spaces_are_removed() -> None:
    assert subject_shape("  RE: Fwd:   Next   steps ", None, None) == "next steps"


def test_quoted_part_is_removed() -> None:
    assert subject_shape("Next steps > earlier text", None, None) == "next steps"


def test_at_most_200() -> None:
    assert len(subject_shape("a" * 500, None, None)) == 200


def test_empty_subject_is_empty() -> None:
    assert subject_shape("", None, None) == ""
