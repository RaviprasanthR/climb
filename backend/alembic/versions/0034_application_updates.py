"""Application updates from email (feature 007, data-model.md).

Every step of an application can arrive by email and update the job: a job gets an outcome
(rejected, offer, closed), a reading can be any event and keeps why it waited, the same email is
caught across both Gmail accounts by a key, a check has a scope (all, alerts, updates) and counts
what it dropped, and the person's corrections are remembered by sender and subject shape. Nothing
here sends anything, and no email body is stored.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "app"
READINGS = "application_readings"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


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
OUTCOMES = ("rejected", "offer", "closed")
REASONS = (
    "two_jobs",
    "no_job",
    "no_company",
    "not_sure",
    "ai_not_job",
    "closed_job",
    "earlier_step",
)
OLD_KINDS = ("confirmation", "alert", "unsure")
NEW_KINDS = ("confirmation", "update", "alert", "unsure")
OLD_READ_BY = ("fixed", "ai")
NEW_READ_BY = ("fixed", "rules", "correction", "ai")
OLD_CHANGES = ("created", "moved", "matched", "left_for_person", "none")
NEW_CHANGES = (
    *OLD_CHANGES,
    "recorded",
    "round_added",
    "round_updated",
    "outcome_set",
    "waiting",
    "dismissed",
)
OLD_TRIGGERS = ("daily", "button", "search_now")
NEW_TRIGGERS = (*OLD_TRIGGERS, "home")
OLD_RUN_MODES = ("rules_and_ai", "rules_only", "mail_alerts")
NEW_RUN_MODES = (*OLD_RUN_MODES, "mail_updates")


def _swap(table: str, name: str, condition: str) -> None:
    op.drop_constraint(f"ck_{table}_{name}", table, type_="check", schema=S)
    op.create_check_constraint(f"ck_{table}_{name}", table, condition, schema=S)


def _ck(name: str, condition: str) -> None:
    op.create_check_constraint(f"ck_{READINGS}_{name}", READINGS, condition, schema=S)


def upgrade() -> None:
    # the job's outcome: set exactly with its date
    op.add_column("jobs", sa.Column("outcome", sa.Text()), schema=S)
    op.add_column("jobs", sa.Column("outcome_on", sa.Date()), schema=S)
    op.create_check_constraint(
        "ck_jobs_outcome_values", "jobs", "outcome IS NULL OR " + _in("outcome", OUTCOMES), schema=S
    )
    op.create_check_constraint(
        "ck_jobs_outcome_on_iff_outcome",
        "jobs",
        "(outcome IS NULL) = (outcome_on IS NULL)",
        schema=S,
    )

    # readings: any event, why one waited, which account, the key that catches a repeat
    _swap(READINGS, "kind_values", _in("kind", NEW_KINDS))
    _swap(READINGS, "read_by_values", _in("read_by", NEW_READ_BY))
    _swap(READINGS, "change_values", _in("change", NEW_CHANGES))
    # an AI "not sure" or "not a job email" is an unsure reading that waits or is dismissed
    _swap(
        READINGS,
        "change_only_confirmed",
        "kind IN ('confirmation', 'update') OR change IN ('none', 'waiting', 'dismissed')",
    )
    for column in (
        sa.Column("event", sa.Text()),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "candidates",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("message_key", sa.Text()),
        sa.Column("subject", sa.Text()),
        sa.Column("subject_shape", sa.Text()),
        sa.Column("round_number", sa.Integer()),
        sa.Column("interview_at", sa.DateTime(timezone=True)),
        sa.Column(
            "after",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("account", sa.Text()),
    ):
        op.add_column(READINGS, column, schema=S)
    _ck("event_values", "event IS NULL OR " + _in("event", EVENTS))
    _ck("reason_values", "reason IS NULL OR " + _in("reason", REASONS))
    _ck("waiting_has_reason", "change <> 'waiting' OR reason IS NOT NULL")
    _ck("candidates_array", "jsonb_typeof(candidates) = 'array'")
    _ck("after_object", "jsonb_typeof(after) = 'object'")
    _ck("subject_length", "char_length(subject) <= 200")
    _ck("subject_shape_length", "char_length(subject_shape) <= 200")
    _ck("round_number_positive", "round_number IS NULL OR round_number >= 1")
    _ck("account_values", "account IS NULL OR account IN ('job_search', 'linkedin')")
    op.create_unique_constraint(f"uq_{READINGS}_message_key", READINGS, ["message_key"], schema=S)

    # a round remembers the reading that added it, so Undo removes only that round
    op.add_column(
        "interview_rounds",
        sa.Column(
            "from_reading_id",
            sa.Uuid(),
            sa.ForeignKey(
                f"{S}.{READINGS}.id",
                name="fk_interview_rounds_from_reading_id_application_readings",
                ondelete="SET NULL",
            ),
        ),
        schema=S,
    )
    op.create_index(
        "ix_interview_rounds_from_reading_id",
        "interview_rounds",
        ["from_reading_id"],
        schema=S,
        postgresql_where=sa.text("from_reading_id IS NOT NULL"),
    )

    # checks: which kind, and what was dropped, applied or left waiting
    _swap("mail_checks", "trigger_values", _in("trigger", NEW_TRIGGERS))
    op.add_column(
        "mail_checks", sa.Column("scope", sa.Text(), server_default="all", nullable=False), schema=S
    )
    for counter in ("dropped", "updates_applied", "updates_waiting"):
        op.add_column(
            "mail_checks",
            sa.Column(counter, sa.Integer(), server_default="0", nullable=False),
            schema=S,
        )
    op.create_check_constraint(
        "ck_mail_checks_scope_values",
        "mail_checks",
        _in("scope", ("all", "alerts", "updates")),
        schema=S,
    )
    op.create_check_constraint(
        "ck_mail_checks_update_counts_not_negative",
        "mail_checks",
        "dropped >= 0 AND updates_applied >= 0 AND updates_waiting >= 0",
        schema=S,
    )

    # an updates check never adds to Explore, so it needs no approved search rules
    _swap("search_runs", "mode_values", _in("mode", NEW_RUN_MODES))
    op.alter_column("search_runs", "rule_set_id", nullable=True, schema=S)
    op.create_check_constraint(
        "ck_search_runs_rule_set_required",
        "search_runs",
        "rule_set_id IS NOT NULL OR mode = 'mail_updates'",
        schema=S,
    )
    # and it runs beside a search, so it has its own one-at-a-time lock
    op.create_index(
        "uq_workflow_runs_one_active_mail_updates",
        "workflow_runs",
        ["workflow"],
        unique=True,
        schema=S,
        postgresql_where=sa.text(
            "workflow = 'mail_updates' AND status IN ('queued', 'running', 'paused')"
        ),
    )

    op.create_table(
        "mail_corrections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sender", sa.Text(), nullable=False),
        sa.Column("subject_shape", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("from_reading_id", sa.Uuid()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_mail_corrections"),
        sa.ForeignKeyConstraint(
            ["from_reading_id"],
            [f"{S}.{READINGS}.id"],
            name="fk_mail_corrections_from_reading_id_application_readings",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("sender", "subject_shape", name="uq_mail_corrections_sender"),
        sa.CheckConstraint(
            "char_length(sender) BETWEEN 3 AND 320", name="ck_mail_corrections_sender_length"
        ),
        sa.CheckConstraint(
            "char_length(subject_shape) BETWEEN 1 AND 200",
            name="ck_mail_corrections_subject_shape_length",
        ),
        sa.CheckConstraint(
            _in("answer", ("not_job", *EVENTS)), name="ck_mail_corrections_answer_values"
        ),
        schema=S,
    )
    op.create_index(
        "ix_mail_corrections_from_reading_id",
        "mail_corrections",
        ["from_reading_id"],
        schema=S,
        postgresql_where=sa.text("from_reading_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("mail_corrections", schema=S)
    op.drop_index("uq_workflow_runs_one_active_mail_updates", table_name="workflow_runs", schema=S)

    # an updates check has no rule set, so its runs cannot stay
    op.execute("DELETE FROM app.search_runs WHERE mode = 'mail_updates'")
    op.drop_constraint("ck_search_runs_rule_set_required", "search_runs", type_="check", schema=S)
    op.alter_column("search_runs", "rule_set_id", nullable=False, schema=S)
    _swap("search_runs", "mode_values", _in("mode", OLD_RUN_MODES))

    op.execute("UPDATE app.mail_checks SET trigger = 'button' WHERE trigger = 'home'")
    op.drop_constraint(
        "ck_mail_checks_update_counts_not_negative", "mail_checks", type_="check", schema=S
    )
    op.drop_constraint("ck_mail_checks_scope_values", "mail_checks", type_="check", schema=S)
    for column in ("updates_waiting", "updates_applied", "dropped", "scope"):
        op.drop_column("mail_checks", column, schema=S)
    _swap("mail_checks", "trigger_values", _in("trigger", OLD_TRIGGERS))

    op.drop_index("ix_interview_rounds_from_reading_id", table_name="interview_rounds", schema=S)
    op.drop_column("interview_rounds", "from_reading_id", schema=S)

    # readings of the new kinds cannot satisfy the old checks, so they go; the jobs they changed
    # keep their changes, only the records that offered Undo disappear
    op.execute(
        "DELETE FROM app.application_readings WHERE kind = 'update' "
        "OR read_by IN ('rules', 'correction') OR change IN "
        "('recorded', 'round_added', 'round_updated', 'outcome_set', 'waiting', 'dismissed')"
    )
    op.drop_constraint(f"uq_{READINGS}_message_key", READINGS, type_="unique", schema=S)
    for name in (
        "account_values",
        "round_number_positive",
        "subject_shape_length",
        "subject_length",
        "after_object",
        "candidates_array",
        "waiting_has_reason",
        "reason_values",
        "event_values",
    ):
        op.drop_constraint(f"ck_{READINGS}_{name}", READINGS, type_="check", schema=S)
    for column in (
        "account",
        "after",
        "interview_at",
        "round_number",
        "subject_shape",
        "subject",
        "message_key",
        "candidates",
        "reason",
        "event",
    ):
        op.drop_column(READINGS, column, schema=S)
    _swap(READINGS, "change_only_confirmed", "kind = 'confirmation' OR change = 'none'")
    _swap(READINGS, "change_values", _in("change", OLD_CHANGES))
    _swap(READINGS, "read_by_values", _in("read_by", OLD_READ_BY))
    _swap(READINGS, "kind_values", _in("kind", OLD_KINDS))

    op.drop_constraint("ck_jobs_outcome_on_iff_outcome", "jobs", type_="check", schema=S)
    op.drop_constraint("ck_jobs_outcome_values", "jobs", type_="check", schema=S)
    op.drop_column("jobs", "outcome_on", schema=S)
    op.drop_column("jobs", "outcome", schema=S)
