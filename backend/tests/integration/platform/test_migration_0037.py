"""008 T002: migration 0037 lets a connection request have a reason other than a listed job."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

JOB = (
    "INSERT INTO app.jobs (id, company_name, title, description, state, first_seen_at, "
    "last_seen_at, created_at, updated_at) VALUES (gen_random_uuid(), 'Acme', 'Engineer', '', "
    "'explore', now(), now(), now(), now()) RETURNING id"
)
RECORD = (
    "INSERT INTO app.outreach_records (id, job_id, channel, sent_on, recorded_by, undo_until, "
    "created_at, updated_at) VALUES (gen_random_uuid(), :job, 'connection_request', "
    "'2026-12-01', 'job_page', now(), now(), now()) RETURNING id"
)
LISTED = (
    "INSERT INTO app.connection_requests (id, job_id, contact_name, outreach_record_id, sent_on, "
    "status, remind_on, created_at, updated_at) VALUES (gen_random_uuid(), :job, 'Priya Rao', "
    ":record, '2026-12-01', 'pending', '2026-12-08', now(), now())"
)
OUTSIDE = (
    "INSERT INTO app.connection_requests (id, reason, job_id, contact_name, outreach_record_id, "
    "sent_on, status, remind_on, source_link, source_title, source_company, recipient_key, "
    "source_key, note, created_at, updated_at) VALUES (gen_random_uuid(), :reason, :job, "
    "'Priya Rao', NULL, '2026-12-01', :status, '2026-12-08', :link, :title, :company, "
    ":rkey, :skey, :note, now(), now())"
)
GOOD: dict[str, Any] = {
    "reason": "post",
    "job": None,
    "status": "pending",
    "link": "https://www.linkedin.com/posts/p-1",
    "title": None,
    "company": None,
    "rkey": "priyarao",
    "skey": "linkedin.com/posts/p-1",
    "note": None,
}


def _rejects(engine: Engine, params: dict[str, Any]) -> None:
    with engine.begin() as conn, pytest.raises(DBAPIError):
        conn.execute(text(OUTSIDE), GOOD | params)


def _listed(conn: Connection) -> Any:
    job = conn.execute(text(JOB)).scalar_one()
    record = conn.execute(text(RECORD), {"job": job}).scalar_one()
    conn.execute(text(LISTED), {"job": job, "record": record})
    return job


def test_FR018_old_requests_become_listed_job_requests(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "0036")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            conn.execute(text(JOB))
            job = conn.execute(text("SELECT id FROM app.jobs")).scalar_one()
            record = conn.execute(text(RECORD), {"job": job}).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO app.connection_requests (id, job_id, contact_name, "
                    "outreach_record_id, sent_on, status, remind_on, created_at, updated_at) "
                    "VALUES (gen_random_uuid(), :job, 'Priya Rao', :record, '2026-12-01', "
                    "'pending', '2026-12-08', now(), now())"
                ),
                {"job": job, "record": record},
            )
        command.upgrade(cfg, "0037")
        with engine.connect() as conn:
            reason = conn.execute(text("SELECT reason FROM app.connection_requests")).scalar_one()
        assert reason == "job"
    finally:
        engine.dispose()


def test_FR001_FR002_FR005_constraints_tie_each_reason_to_its_fields(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            job = _listed(conn)
            conn.execute(text(OUTSIDE), GOOD)
            conn.execute(
                text(OUTSIDE),
                GOOD
                | {
                    "reason": "posting",
                    "link": "https://careers.globex.example/42",
                    "skey": "careers.globex.example/42",
                    "title": "Backend Engineer",
                    "company": "Globex",
                },
            )
            # a closed request does not block a new one for the same person and link
            conn.execute(
                text(
                    "UPDATE app.connection_requests SET status = 'gave_up', "
                    "closed_on = '2026-12-09' WHERE source_key = 'linkedin.com/posts/p-1'"
                )
            )
            conn.execute(text(OUTSIDE), GOOD)
        # FR-005: a second open request for the same person and link
        _rejects(engine, {})
        for bad in (
            {"reason": "lost"},
            {"reason": "job"},  # job reason needs a job and carries no source fields
            {"job": job},  # a post with a job
            {"link": None},
            {"rkey": None},
            {"skey": None},
            {"reason": "posting"},  # a posting needs title and company
            {"reason": "posting", "title": "Engineer"},
            {"note": "x" * 5001},  # 0038: a whole pasted post fits
            {"link": "https://x.example/" + "a" * 2000, "skey": "other"},
        ):
            _rejects(engine, bad)
        with engine.begin() as conn:
            record = conn.execute(text(RECORD), {"job": job}).scalar_one()
            with pytest.raises(DBAPIError):  # a listed request has no source fields
                conn.execute(
                    text(
                        "INSERT INTO app.connection_requests (id, reason, job_id, contact_name, "
                        "outreach_record_id, sent_on, status, remind_on, source_link, created_at,"
                        " updated_at) VALUES (gen_random_uuid(), 'job', :job, 'X', :record, "
                        "'2026-12-01', 'pending', '2026-12-08', 'https://x.example', now(), now())"
                    ),
                    {"job": job, "record": record},
                )
    finally:
        engine.dispose()


def test_FR018_downgrade_removes_outside_requests_and_keeps_listed_ones(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            _listed(conn)
            conn.execute(text(OUTSIDE), GOOD)
        command.downgrade(cfg, "0036")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM app.connection_requests")).scalar() == 1
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
