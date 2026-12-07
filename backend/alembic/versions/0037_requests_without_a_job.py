"""Connection requests without a listed job (feature 008, data-model.md).

A request gets a reason: a listed job (as before), a LinkedIn post, or a job posting outside the
list. Nothing here sends anything.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "app"
T = "connection_requests"
LENGTHS = {
    "recipient_role": 120,
    "recipient_profile_link": 500,
    "source_link": 2000,
    "source_title": 200,
    "source_company": 120,
    "note": 500,
}
CHECKS = {
    "reason_values": "reason IN ('job', 'post', 'posting')",
    "job_iff_listed": "(reason = 'job') = (job_id IS NOT NULL)",
    "outside_has_link": (
        "reason = 'job' OR (source_link IS NOT NULL AND recipient_key IS NOT NULL"
        " AND source_key IS NOT NULL)"
    ),
    "posting_has_title_company": (
        "reason <> 'posting' OR (source_title IS NOT NULL AND source_company IS NOT NULL)"
    ),
    "listed_has_no_source": (
        "reason <> 'job' OR (source_link IS NULL AND source_title IS NULL"
        " AND source_company IS NULL AND recipient_key IS NULL AND source_key IS NULL)"
    ),
    **{f"{c}_length": f"char_length({c}) <= {n}" for c, n in LENGTHS.items()},
}


def upgrade() -> None:
    op.add_column(T, sa.Column("reason", sa.Text(), server_default="job", nullable=False), schema=S)
    for column in (*LENGTHS, "recipient_key", "source_key"):
        op.add_column(T, sa.Column(column, sa.Text()), schema=S)
    op.add_column(T, sa.Column("recording_undo_until", sa.DateTime(timezone=True)), schema=S)
    op.alter_column(T, "job_id", nullable=True, schema=S)
    op.alter_column(T, "outreach_record_id", nullable=True, schema=S)
    for name, condition in CHECKS.items():
        op.create_check_constraint(f"ck_{T}_{name}", T, condition, schema=S)
    op.create_index(
        "uq_connection_requests_open_outside",
        T,
        ["recipient_key", "source_key"],
        unique=True,
        schema=S,
        postgresql_where=sa.text("reason <> 'job' AND status IN ('pending', 'accepted')"),
    )
    op.create_index("ix_connection_requests_reason", T, ["reason"], schema=S)


def downgrade() -> None:
    # they cannot exist in the old shape
    op.execute("DELETE FROM app.connection_requests WHERE reason <> 'job'")
    op.drop_index("ix_connection_requests_reason", table_name=T, schema=S)
    op.drop_index("uq_connection_requests_open_outside", table_name=T, schema=S)
    for name in CHECKS:
        op.drop_constraint(f"ck_{T}_{name}", T, type_="check", schema=S)
    op.alter_column(T, "outreach_record_id", nullable=False, schema=S)
    op.alter_column(T, "job_id", nullable=False, schema=S)
    for column in (
        "recording_undo_until",
        "source_key",
        "recipient_key",
        *reversed(list(LENGTHS)),
        "reason",
    ):
        op.drop_column(T, column, schema=S)
