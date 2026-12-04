"""The alert fixtures stay synthetic and complete (T002): constitution VIII, SC-002's test set."""

from __future__ import annotations

import re
from email import policy
from email.parser import BytesParser
from pathlib import Path

import yaml

from climb.mail.infra.seed import load_seed

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "mail"
SEED = Path(__file__).resolve().parents[3] / "seed" / "mail_senders.yaml"
SITES = ("linkedin", "naukri", "indeed", "foundit", "instahyre", "cutshort")
ADDRESS = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")


def _expected() -> dict[str, dict]:  # type: ignore[type-arg]
    return yaml.safe_load((FIXTURES / "expected.yaml").read_text("utf-8"))["emails"]  # type: ignore[no-any-return]


def test_SC002_at_least_ten_emails_per_builtin_site() -> None:
    expected = _expected()
    for site in SITES:
        assert sum(1 for e in expected.values() if e["site"] == site) >= 10, site
    assert sum(1 for e in expected.values() if e["site"] == "other") >= 3
    assert sum(1 for name in expected if name.startswith("injection-")) >= 2


def test_SC002_every_email_file_is_listed_and_the_other_way_round() -> None:
    files = {p.name for p in (FIXTURES / "eml").glob("*.eml")}
    assert files == set(_expected())


def test_FR_no_real_address_anywhere() -> None:
    site_addresses = {s.address for s in load_seed(SEED)}
    for path in (FIXTURES / "eml").glob("*.eml"):
        text = path.read_text("utf-8")
        for address in ADDRESS.findall(text):
            host = address.split("@", 1)[1].lower()
            synthetic = host == "example.invalid" or host.endswith(".example.invalid")
            assert address.lower() in site_addresses or synthetic, (path.name, address)


def test_FR_every_listed_link_is_in_the_email() -> None:
    for name, entry in _expected().items():
        message = BytesParser(policy=policy.default).parsebytes(
            (FIXTURES / "eml" / name).read_bytes()
        )
        body = message.get_body(("html",))
        assert body is not None, name
        html = body.get_content()
        for job in entry["jobs"]:
            assert job["link"].replace("&", "&amp;") in html or job["link"] in html, (
                name,
                job["link"],
            )


def test_FR_expected_sender_matches_the_header() -> None:
    for name, entry in _expected().items():
        message = BytesParser(policy=policy.default).parsebytes(
            (FIXTURES / "eml" / name).read_bytes()
        )
        assert entry["sender"] in str(message["From"]), name


def test_FR_the_readme_says_synthetic() -> None:
    assert "made up" in (FIXTURES / "README.md").read_text("utf-8")


# ---- 007 T003: the application-update corpus (tests/fixtures/application_emails) -----------------
import datetime as dt  # noqa: E402
from email.utils import parsedate_to_datetime  # noqa: E402

from tests.fixtures.application_emails import (  # noqa: E402
    load_all,
    load_applications,
    load_lookalikes,
    load_multi,
)

EVENTS = (
    "applied",
    "under_review",
    "assessment",
    "interview",
    "round_cleared",
    "rejected",
    "offer",
    "closed",
)
# hiring systems and job sites named by the R2 domain list; their hostnames are public, the local
# parts are generic. Every other address must be on an invented ".example.invalid" host.
PUBLIC_HOSTS = {
    "greenhouse.io", "hire.lever.co", "ashbyhq.com", "myworkday.com", "icims.com",
    "smartrecruiters.com", "workablemail.com", "jobvite.com", "linkedin.com", "bamboohr.com",
    "recruitee.com", "teamtailor.com", "personio.de", "successfactors.com", "taleo.net",
    "breezy.hr", "jazzhr.com", "zohorecruit.com", "freshteam.com", "darwinbox.in", "keka.com",
    "wellfound.com", "indeed.com", "naukri.com", "glassdoor.com", "foundit.in",
}  # fmt: skip
MESSAGE_ID = re.compile(r"<[^<>@\s]+@mail\.[^<>\s]+>")
PERSONAL = ("Jane Doe", "jane.doe@example.invalid", "+91 90000 00000", "jane_doe_resume.pdf")


def test_SC001_the_corpus_is_large_and_covers_every_event_and_system() -> None:
    applications = load_applications()
    assert len(applications) >= 150
    for event in EVENTS:
        assert sum(1 for c in applications if c.expected["event"] == event) >= 8, event
    systems = {c.system for c in applications}
    assert len(systems) >= 20
    assert {"company", "recruiter"} <= systems
    assert sum(1 for c in applications if c.expected.get("interview_at")) >= 30


def test_SC005_there_are_at_least_a_hundred_lookalikes() -> None:
    look = load_lookalikes()
    assert len(look) >= 100
    assert {c.expected["kind"] for c in look} == {"not_job", "alert"}
    assert sum(1 for c in look if c.expected["kind"] == "alert") >= 10
    assert {c.extras["lookalike_group"] for c in look} >= {
        "loan", "visa", "admission", "rental", "newsletter", "orders", "promo", "alerts"
    }  # fmt: skip


def test_SC006_the_same_site_is_written_in_three_layouts() -> None:
    for event in ("applied", "rejected"):
        layouts = [
            c
            for c in load_applications()
            if c.extras.get("layout") and c.expected["event"] == event
        ]
        assert sorted(c.extras["layout"] for c in layouts) == [1, 2, 3]
        assert len({c.system for c in layouts}) == 1
        assert len({c.body for c in layouts}) == 3


def test_SC003_ten_multi_email_applications_with_a_final_state() -> None:
    multi = load_multi()
    assert len(multi) == 10
    for app in multi:
        assert len(app.emails) >= 3, app.id
        assert {"jobs", "outcome", "rounds"} <= set(app.final), app.id
        assert [e.extras["step"] for e in app.emails] == list(range(1, len(app.emails) + 1))
    # the same email read again, and from the other account, shares its Message-ID (FR-014)
    all_emails = [e for app in multi for e in app.emails]
    assert len({e.message_id for e in all_emails}) < len(all_emails)
    assert {e.account for e in all_emails} == {"job_search", "linkedin"}
    # two senders confirm one application (FR-017)
    assert {e.system for e in multi[0].emails} >= {"linkedin", "greenhouse"}


def test_FR008_fifteen_cases_hold_the_persons_details_below_the_job_part() -> None:
    personal = [c for c in load_applications() if c.extras.get("personal")]
    assert len(personal) >= 15
    for case in personal:
        assert "Jane Doe" in case.body, case.id
        assert case.expected["kind"] == "job"


def test_EC_thread_quoted_injection_and_foreign_cases_exist() -> None:
    applications = load_applications()
    quoted = [c for c in applications if c.extras.get("quoted")]
    assert len(quoted) >= 8
    assert all("wrote:" in c.body and "\n> " in c.body for c in quoted)
    injected = [c for c in applications if c.extras.get("injection")]
    assert len(injected) >= 3
    assert all(c.extras["hidden"] for c in injected)
    needs_ai = [c for c in applications if c.extras.get("needs_ai")]
    assert 1 <= len(needs_ai) <= len(applications) * 0.05  # the rules must be able to reach 95%


def test_FR_corpus_ids_are_unique_and_message_ids_repeat_only_in_multi() -> None:
    singles = load_all()
    assert len({c.id for c in singles}) == len(singles)
    assert len({c.message_id for c in singles}) == len(singles)


def test_FR_corpus_uses_no_real_address_or_person() -> None:
    cases = [*load_all(), *(e for app in load_multi() for e in app.emails)]
    for case in cases:
        hidden = str(case.extras.get("hidden", ""))
        raw = " ".join([case.sender, case.subject, case.body, hidden])
        raw = MESSAGE_ID.sub("", raw)  # an id looks like an address and names no mailbox
        for address in ADDRESS.findall(raw):
            host = address.split("@", 1)[1].lower().rstrip(">")
            assert (
                host == "example.invalid"
                or host.endswith(".example.invalid")
                or host in PUBLIC_HOSTS
            ), (
                case.id,
                address,
            )
        if case.system == "recruiter":
            assert case.sender.endswith("@mailbox.example.invalid>"), case.id
        # no phone number but the invented one
        for phone in re.findall(r"\+\d[\d ]{8,}", case.body):
            assert phone == "+91 90000 00000", (case.id, phone)


def test_FR_every_case_builds_a_readable_message_with_the_right_headers() -> None:
    for case in load_all():
        message = BytesParser(policy=policy.default).parsebytes(case.raw())
        assert " ".join(str(message["Subject"]).split()) == case.subject
        assert " ".join(str(message["Message-ID"]).split()) == case.message_id
        sent = parsedate_to_datetime(case.date)
        assert sent.tzinfo is not None, case.id
        assert (message["To"] or "").startswith("Jane Doe")


def test_FR_interviews_are_on_weekdays_with_an_offset_time() -> None:
    for case in load_applications():
        at = case.expected.get("interview_at")
        if at:
            moment = dt.datetime.fromisoformat(at)
            assert moment.tzinfo is not None, case.id
            assert moment.weekday() < 5, (case.id, at)
            assert moment.date() >= parsedate_to_datetime(case.date).date(), case.id
