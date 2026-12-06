"""Index application_readings.mail_check_id, the foreign key Delete all sets to NULL.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "app"


def upgrade() -> None:
    op.create_index(
        "ix_application_readings_mail_check_id",
        "application_readings",
        ["mail_check_id"],
        schema=S,
        postgresql_where="mail_check_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_application_readings_mail_check_id", table_name="application_readings", schema=S
    )
