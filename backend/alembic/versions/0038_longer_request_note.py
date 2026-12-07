"""A connection request's note holds a whole pasted LinkedIn post: up to 5000 characters, as a
company note (008, changed 2026-12-07; it was 500).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "app"
T = "connection_requests"
NAME = f"ck_{T}_note_length"  # as 0037 named it (the convention adds its prefix again)


def _limit(n: int) -> None:
    op.drop_constraint(NAME, T, schema=S, type_="check")
    op.create_check_constraint(NAME, T, f"char_length(note) <= {n}", schema=S)


def upgrade() -> None:
    _limit(5000)


def downgrade() -> None:
    op.execute(f"UPDATE {S}.{T} SET note = left(note, 500) WHERE char_length(note) > 500")  # noqa: S608
    _limit(500)
