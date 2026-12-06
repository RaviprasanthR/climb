"""One Gmail account: drop what the second (LinkedIn) account needed.

Climb reads one Gmail account. The person points LinkedIn's mail at it in LinkedIn's own settings
(a second address can be made primary there), so the role of a connection, the accounts a check
read and the account an application reading came from are gone. A connection of the LinkedIn role
is removed.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "app"
ROLES = ("job_search", "linkedin")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.drop_constraint(
        "ck_application_readings_account_values", "application_readings", type_="check", schema=S
    )
    op.drop_column("application_readings", "account", schema=S)

    op.drop_constraint("ck_mail_checks_accounts_array", "mail_checks", type_="check", schema=S)
    op.drop_column("mail_checks", "accounts", schema=S)

    op.execute("DELETE FROM app.mail_connection WHERE role <> 'job_search'")
    op.drop_constraint(
        "uq_mail_connection_provider_role", "mail_connection", type_="unique", schema=S
    )
    op.create_unique_constraint(
        "uq_mail_connection_provider", "mail_connection", ["provider"], schema=S
    )
    op.drop_constraint("ck_mail_connection_role_values", "mail_connection", type_="check", schema=S)
    op.drop_column("mail_connection", "role", schema=S)


def downgrade() -> None:
    op.add_column(
        "mail_connection",
        sa.Column("role", sa.Text(), server_default="job_search", nullable=False),
        schema=S,
    )
    op.create_check_constraint(
        "ck_mail_connection_role_values", "mail_connection", _in("role", ROLES), schema=S
    )
    op.drop_constraint("uq_mail_connection_provider", "mail_connection", type_="unique", schema=S)
    op.create_unique_constraint(
        "uq_mail_connection_provider_role", "mail_connection", ["provider", "role"], schema=S
    )
    op.add_column(
        "mail_checks",
        sa.Column(
            "accounts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        schema=S,
    )
    op.create_check_constraint(
        "ck_mail_checks_accounts_array", "mail_checks", "jsonb_typeof(accounts) = 'array'", schema=S
    )
    op.add_column("application_readings", sa.Column("account", sa.Text()), schema=S)
    op.create_check_constraint(
        "ck_application_readings_account_values",
        "application_readings",
        "account IS NULL OR " + _in("account", ROLES),
        schema=S,
    )
