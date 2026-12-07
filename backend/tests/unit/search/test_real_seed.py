"""T057: the shipped company list (`backend/seed/companies.yaml`).

These tests read the real file. They guard what must never ship: contact data, notes, and sources
Climb must not read.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from climb.search.application.seed import ALLOWED_FIELDS, read_seed
from climb.search.domain.vendors import ENABLED_VENDORS

SEED = Path(__file__).resolve().parents[3] / "seed" / "companies.yaml"
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# sites Climb never reads (constitution VII); their companies are checked by hand
NEVER_READ_HOSTS = (
    "linkedin.com",
    "wellfound.com",
    "naukri.com",
    "indeed.com",
    "glassdoor.com",
    "instahyre.com",
)


@pytest.fixture(scope="module")
def rows() -> list[dict[str, object]]:
    return read_seed(SEED)


def test_constitution_VIII_seed_has_only_company_columns(rows: list[dict[str, object]]) -> None:
    assert rows, "the shipped company list is empty"
    for row in rows:
        assert set(row) <= ALLOWED_FIELDS
    text = SEED.read_text("utf-8").lower()
    assert "@" not in text, "an email address is in the company list"
    assert "linkedin.com/in/" not in text, "a person's profile link is in the company list"


def test_seed_keys_are_unique_slugs(rows: list[dict[str, object]]) -> None:
    keys = [str(row["key"]) for row in rows]
    assert len(keys) == len(set(keys))
    assert all(SLUG.fullmatch(key) for key in keys)


def test_seed_has_the_whole_sheet(rows: list[dict[str, object]]) -> None:
    # the 2026-12-07 sheet (158 rows; Gallabox is listed twice) and the two companies of the
    # first sheet's second tab, which the newer sheets do not list
    assert len(rows) == 159
    names = {str(row["name"]) for row in rows}
    assert {"Quivly AI", "Drivetrain", "Oracle", "IBM", "Kathaipetti", "Cyrino"} <= names
    by_key = {str(row["key"]): row for row in rows}
    assert by_key["metropolis"]["ats_vendor"] == "greenhouse"
    assert by_key["contentstack"]["resolution"] == "careers_page"
    assert (by_key["sprinto"]["ats_vendor"], by_key["sprinto"]["board_id"]) == ("lever", "Sprinto")


def test_seed_keeps_every_place_of_a_company(rows: list[dict[str, object]]) -> None:
    by_key = {str(row["key"]): row for row in rows}
    assert by_key["yavar-ai"]["city"] == "Chennai, Bengaluru, Remote"
    assert by_key["parsewave"]["city"] == "Remote"


def test_seed_a_careers_email_becomes_no_link(rows: list[dict[str, object]]) -> None:
    # the sheet gives an email address instead of a careers page for these; the address is dropped
    by_key = {str(row["key"]): row for row in rows}
    for key in ("seewise-ai", "odyssey-technologies-ltd"):
        assert "careers_url" not in by_key[key]
        assert by_key[key]["resolution"] == "unresolved"


def test_seed_links_carry_no_tracking(rows: list[dict[str, object]]) -> None:
    for row in rows:
        for name in ("website", "careers_url"):
            query = urlsplit(str(row.get(name) or "")).query
            assert not re.search(r"(^|&)(gclid|gbraid|_gl|srsltid|utm_[a-z]+)=", query), row["key"]


def test_seed_boards_use_only_enabled_providers(rows: list[dict[str, object]]) -> None:
    for row in rows:
        if row.get("ats_vendor"):
            assert row["ats_vendor"] in ENABLED_VENDORS, row["key"]
            assert row["resolution"] == "verified", row["key"]


def test_seed_never_points_at_sites_we_do_not_read(rows: list[dict[str, object]]) -> None:
    for row in rows:
        host = (urlsplit(str(row.get("careers_url") or "")).hostname or "").lower()
        if any(host == site or host.endswith("." + site) for site in NEVER_READ_HOSTS):
            assert row["resolution"] == "check_manually", row["key"]


def test_seed_companies_without_a_careers_link_are_unresolved(
    rows: list[dict[str, object]],
) -> None:
    for row in rows:
        if not row.get("careers_url"):
            assert row["resolution"] == "unresolved", row["key"]
        if row["resolution"] == "careers_page":
            assert row.get("careers_url"), row["key"]
