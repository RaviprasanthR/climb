"""008 (2026-12-07): migration 0038 lets a request's note hold a whole pasted LinkedIn post."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from tests.integration.platform.test_migration_0037 import GOOD, OUTSIDE


def test_FR002_a_note_of_5000_characters_fits_and_downgrade_cuts_it_to_500(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> None:
    cfg = make_alembic_config(fresh_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(fresh_database_url)
    try:
        with engine.begin() as conn:
            conn.execute(text(OUTSIDE), GOOD | {"note": "x" * 5000})
        with engine.begin() as conn, pytest.raises(DBAPIError):
            conn.execute(text(OUTSIDE), GOOD | {"note": "x" * 5001, "skey": "other"})
        command.downgrade(cfg, "0037")
        with engine.connect() as conn:
            note = conn.execute(text("SELECT note FROM app.connection_requests")).scalar_one()
            assert len(note) == 500
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
