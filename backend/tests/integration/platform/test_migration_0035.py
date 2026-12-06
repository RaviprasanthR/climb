"""One Gmail account: the second account's columns are gone and a LinkedIn-role link with them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROW = (
    "INSERT INTO app.mail_connection (id, provider, role, address, state, connected_at, "
    "created_at, updated_at) VALUES (gen_random_uuid(), 'gmail', :role, :address, 'connected', "
    "now(), now(), now())"
)


def test_0035_keeps_the_job_search_link_and_drops_the_role(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "0034")
    engine = create_engine(fresh_database_url)
    params: list[dict[str, Any]] = [
        {"role": "job_search", "address": "me@example.com"},
        {"role": "linkedin", "address": "social@example.com"},
    ]
    try:
        with engine.begin() as conn:
            for p in params:
                conn.execute(text(ROW), p)
        command.upgrade(cfg, "0035")
        with engine.begin() as conn:
            assert conn.execute(
                text("SELECT address FROM app.mail_connection")
            ).scalars().all() == ["me@example.com"]
            columns = (
                conn.execute(
                    text(
                        "SELECT table_name || '.' || column_name FROM information_schema.columns "
                        "WHERE table_schema = 'app'"
                    )
                )
                .scalars()
                .all()
            )
        for gone in (
            "mail_connection.role",
            "mail_checks.accounts",
            "application_readings.account",
        ):
            assert gone not in columns
    finally:
        engine.dispose()
