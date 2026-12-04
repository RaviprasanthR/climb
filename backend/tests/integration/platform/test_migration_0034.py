"""007 T002: migration 0034 adds application updates (data-model.md)."""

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
    "last_seen_at, created_at, updated_at) VALUES (gen_random_uuid(), 'Initech', 'Engineer', "
    "'', 'explore', now(), now(), now(), now()) RETURNING id"
)
READING = (
    "INSERT INTO app.application_readings (id, provider_message_id, sender, received_at, "
    "platform, read_by, kind, change, undo_until, created_at, updated_at, event, reason, "
    "message_key, subject, subject_shape, round_number, account) VALUES (gen_random_uuid(), "
    ":mid, 'jobs@initech.example', now(), 'other', :read_by, :kind, :change, now(), now(), now(), "
    ":event, :reason, :key, :subject, :shape, :round, :account) RETURNING id"
)
ROUND = (
    "INSERT INTO app.interview_rounds (id, job_id, number, kind, state, from_reading_id, "
    "created_at, updated_at) VALUES (gen_random_uuid(), :job, 1, 'technical', 'scheduled', "
    ":reading, now(), now()) RETURNING id"
)
CORRECTION = (
    "INSERT INTO app.mail_corrections (id, sender, subject_shape, answer, created_at, "
    "updated_at) VALUES (gen_random_uuid(), :sender, :shape, :answer, now(), now())"
)
GOOD: dict[str, Any] = {
    "mid": "m1",
    "read_by": "rules",
    "kind": "update",
    "change": "outcome_set",
    "event": "rejected",
    "reason": None,
    "key": "k1",
    "subject": "Your application to Initech",
    "shape": "your application to <company>",
    "round": None,
    "account": "job_search",
}


def _reading(conn: Connection, **over: Any) -> Any:
    return conn.execute(text(READING), GOOD | over).scalar_one()


def _rejects(engine: Engine, sql: str, params: dict[str, Any]) -> None:
    with engine.begin() as conn, pytest.raises(DBAPIError):
        conn.execute(text(sql), params)


def _rejects_reading(engine: Engine, **over: Any) -> None:
    _rejects(engine, READING, GOOD | {"mid": "bad", "key": "kbad"} | over)


def test_T002_jobs_outcome_and_date_go_together(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            job = conn.execute(text(JOB)).scalar_one()
            for outcome in ("rejected", "offer", "closed"):
                conn.execute(
                    text(
                        "UPDATE app.jobs SET outcome = :o, outcome_on = '2026-12-04' WHERE id = :j"
                    ),
                    {"o": outcome, "j": job},
                )
            conn.execute(
                text("UPDATE app.jobs SET outcome = NULL, outcome_on = NULL WHERE id = :j"),
                {"j": job},
            )
        for bad in (
            "outcome = 'rejected', outcome_on = NULL",
            "outcome = NULL, outcome_on = '2026-12-04'",
            "outcome = 'ghosted', outcome_on = '2026-12-04'",
        ):
            _rejects(engine, f"UPDATE app.jobs SET {bad} WHERE id = :j", {"j": job})
    finally:
        engine.dispose()


def test_T002_readings_hold_any_event_and_reject_bad_values(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            reading = _reading(conn)
            job = conn.execute(text(JOB)).scalar_one()
            # a round remembers the reading that added it; the reading going away only clears it
            round_id = conn.execute(text(ROUND), {"job": job, "reading": reading}).scalar_one()
            # an AI "not sure" or "not a job email" waits, and a dismissed one is closed
            _reading(
                conn,
                mid="m2",
                key="k2",
                read_by="ai",
                kind="unsure",
                change="waiting",
                event=None,
                reason="ai_not_job",
            )
            _reading(
                conn, mid="m3", key="k3", kind="unsure", change="dismissed", event=None, reason=None
            )
            # a 004 row is still valid: no key, no event
            _reading(
                conn,
                mid="m4",
                key=None,
                read_by="fixed",
                kind="confirmation",
                change="created",
                event=None,
                subject=None,
                shape=None,
                account=None,
            )
            # a recorded reading says why nothing moved
            _reading(
                conn, mid="m5", key="k5", change="recorded", event="applied", reason="earlier_step"
            )
            conn.execute(text("DELETE FROM app.application_readings WHERE id = :r"), {"r": reading})
            assert (
                conn.execute(
                    text("SELECT from_reading_id FROM app.interview_rounds WHERE id = :r"),
                    {"r": round_id},
                ).scalar()
                is None
            )

        for over in (
            {"event": "ghosted"},
            {"read_by": "magic"},
            {"kind": "newsletter"},
            {"change": "exploded"},
            {"reason": "because"},
            {"account": "work"},
            {"round": 0},
            {"subject": "s" * 201},
            {"shape": "s" * 201},
            {"change": "waiting", "reason": None},  # a waiting email always says why
            {"kind": "alert", "change": "moved"},  # only job emails change a job
            {"key": "k2"},  # the same email twice, from two accounts
        ):
            _rejects_reading(engine, **over)
    finally:
        engine.dispose()


def test_T002_checks_runs_and_corrections(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(CORRECTION),
                {"sender": "hr@initech.example", "shape": "a", "answer": "not_job"},
            )
            conn.execute(
                text(CORRECTION),
                {"sender": "hr@initech.example", "shape": "b", "answer": "rejected"},
            )
        for params in (
            {
                "sender": "hr@initech.example",
                "shape": "a",
                "answer": "offer",
            },  # one answer per shape
            {"sender": "hr@initech.example", "shape": "c", "answer": "maybe"},
            {"sender": "ab", "shape": "c", "answer": "offer"},
            {"sender": "hr@initech.example", "shape": "", "answer": "offer"},
            {"sender": "hr@initech.example", "shape": "s" * 201, "answer": "offer"},
        ):
            _rejects(engine, CORRECTION, params)

        with engine.begin() as conn:
            # the new columns exist with their defaults
            conn.execute(
                text("SELECT scope, dropped, updates_applied, updates_waiting FROM app.mail_checks")
            )
            conn.execute(text("SELECT rule_set_id FROM app.search_runs LIMIT 0"))
            nullable = conn.execute(
                text(
                    "SELECT is_nullable FROM information_schema.columns WHERE "
                    "table_schema = 'app' AND table_name = 'search_runs' "
                    "AND column_name = 'rule_set_id'"
                )
            ).scalar_one()
            assert nullable == "YES"
            index = conn.execute(
                text(
                    "SELECT indexdef FROM pg_indexes WHERE schemaname = 'app' AND "
                    "indexname = 'uq_workflow_runs_one_active_mail_updates'"
                )
            ).scalar_one()
            assert "mail_updates" in index
    finally:
        engine.dispose()


def test_T002_upgrade_and_downgrade(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "0033")
    command.upgrade(cfg, "0034")
    command.downgrade(cfg, "0033")
    engine = create_engine(fresh_database_url)
    try:
        with engine.connect() as conn:
            columns = conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = "
                    "'app' AND table_name = 'jobs' AND column_name LIKE 'outcome%'"
                )
            ).all()
            assert columns == []
    finally:
        engine.dispose()
    command.upgrade(cfg, "head")
