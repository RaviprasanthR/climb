"""Mail tables (feature 002c, data-model.md): the connection, the sender list, the read-once
registry and one row per mail check. No email body, subject or snippet is ever stored (FR-016)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from climb.mail.domain.senders import SITES
from climb.platform.db import APP_SCHEMA, Base, IdTimestampMixin

CONNECTION_STATES = ("connected", "needs_reconnect")
PURPOSES = ("job_alert", "application_update", "connection_update")  # 004, 005
READING_KINDS = ("confirmation", "update", "alert", "unsure")  # 007: "update" is any other event
READING_CHANGES = (
    "created",
    "moved",
    "matched",
    "left_for_person",
    "none",
    "recorded",
    "round_added",
    "round_updated",
    "outcome_set",
    "waiting",
    "dismissed",
)
READ_BY = ("fixed", "rules", "correction", "ai")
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
READING_REASONS = (
    "two_jobs",
    "no_job",
    "no_company",
    "not_sure",
    "ai_not_job",
    "closed_job",
    "earlier_step",
)
CHECK_SCOPES = ("all", "alerts", "updates")
READ_OUTCOMES = ("read", "no_jobs", "unreadable", "needs_ai")
CHECK_TRIGGERS = ("daily", "button", "search_now", "home")
ROLES = ("job_search", "linkedin")  # 005 R6: no linkedin row means the same account
CHECK_ENDINGS = ("finished", "stopped", "access_ended", "gmail_unavailable", "failed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class MailConnectionRow(IdTimestampMixin, Base):
    """The person's link to a mailbox, one per role (005 R6); no row means not connected."""

    __tablename__ = "mail_connection"
    __table_args__ = (
        UniqueConstraint("provider", "role", name="uq_mail_connection_provider_role"),
        CheckConstraint(_in("provider", ("gmail",)), name="provider_values"),
        CheckConstraint(_in("role", ROLES), name="role_values"),
        CheckConstraint(_in("state", CONNECTION_STATES), name="state_values"),
        CheckConstraint("char_length(address) BETWEEN 3 AND 320", name="address_length"),
        CheckConstraint("char_length(last_error) <= 300", name="last_error_length"),
    )

    provider: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, server_default=text("'job_search'"))
    address: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_check_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class MailSenderRow(IdTimestampMixin, Base):
    """A sender address that counts as a mail source: built in, or added by the person."""

    __tablename__ = "mail_senders"
    __table_args__ = (
        UniqueConstraint("address"),
        CheckConstraint("char_length(address) BETWEEN 3 AND 320", name="address_length"),
        CheckConstraint("address = lower(address)", name="address_lower"),
        CheckConstraint(_in("site", SITES), name="site_values"),
        CheckConstraint(_in("purpose", PURPOSES), name="purpose_values"),
    )

    address: Mapped[str] = mapped_column(Text)
    site: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(Text)
    built_in: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class MailCheckRow(IdTimestampMixin, Base):
    """One run of reading mail. The search run it belongs to carries the jobs and decisions."""

    __tablename__ = "mail_checks"
    __table_args__ = (
        UniqueConstraint("search_run_id"),
        CheckConstraint(_in("trigger", CHECK_TRIGGERS), name="trigger_values"),
        CheckConstraint("ended IS NULL OR " + _in("ended", CHECK_ENDINGS), name="ended_values"),
        CheckConstraint(
            "emails_listed >= 0 AND emails_skipped >= 0 AND emails_read >= 0"
            " AND emails_unreadable >= 0",
            name="counts_not_negative",
        ),
        # a finished check's numbers add up (FR-026); a stopped or failed one need not
        CheckConstraint(
            "ended IS DISTINCT FROM 'finished'"
            " OR emails_listed = emails_skipped + emails_read + emails_unreadable",
            name="finished_counts_add_up",
        ),
        CheckConstraint("jsonb_typeof(accounts) = 'array'", name="accounts_array"),
        CheckConstraint("acceptances >= 0", name="acceptances_not_negative"),
        CheckConstraint(_in("scope", CHECK_SCOPES), name="scope_values"),
        CheckConstraint(
            "dropped >= 0 AND updates_applied >= 0 AND updates_waiting >= 0",
            name="update_counts_not_negative",
        ),
    )

    search_run_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.search_runs.id", ondelete="CASCADE")
    )
    trigger: Mapped[str] = mapped_column(Text)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    emails_listed: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    emails_skipped: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    emails_read: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    emails_unreadable: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    more_remaining: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    ended: Mapped[str | None] = mapped_column(Text)
    # 005 FR-024: per account {role, ended}; acceptances read in this check
    accounts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    acceptances: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    # 007: which kind of check, and what it dropped, applied or left waiting
    scope: Mapped[str] = mapped_column(Text, server_default=text("'all'"))
    dropped: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updates_applied: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updates_waiting: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class MailReadMessageRow(IdTimestampMixin, Base):
    """The record that one email was read. Never the email itself."""

    __tablename__ = "mail_read_messages"
    __table_args__ = (
        UniqueConstraint("provider_message_id"),
        CheckConstraint("char_length(provider_message_id) BETWEEN 1 AND 64", name="id_length"),
        CheckConstraint("char_length(sender) BETWEEN 3 AND 320", name="sender_length"),
        CheckConstraint(_in("purpose", PURPOSES), name="purpose_values"),
        CheckConstraint(_in("outcome", READ_OUTCOMES), name="outcome_values"),
        CheckConstraint("jobs_found BETWEEN 0 AND 60", name="jobs_found_range"),
        CheckConstraint("jsonb_typeof(injection_signals) = 'array'", name="signals_array"),
        CheckConstraint("outcome <> 'read' OR reader IS NOT NULL", name="read_has_reader"),
        CheckConstraint("outcome = 'read' OR jobs_found = 0", name="jobs_only_when_read"),
        Index(
            "ix_mail_read_messages_mail_check_id",
            "mail_check_id",
            postgresql_where=text("mail_check_id IS NOT NULL"),
        ),
    )

    provider_message_id: Mapped[str] = mapped_column(Text)
    sender: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    purpose: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    reader: Mapped[str | None] = mapped_column(Text)
    jobs_found: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    injection_signals: Mapped[list[Any]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    mail_check_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.mail_checks.id", ondelete="SET NULL")
    )
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationReadingRow(IdTimestampMixin, Base):
    """One application confirmation that was read (004 data-model.md). Job fields only: never the
    email body or the person's own application data (FR-010, FR-011)."""

    __tablename__ = "application_readings"
    __table_args__ = (
        UniqueConstraint("provider_message_id"),
        UniqueConstraint("message_key"),
        CheckConstraint("char_length(provider_message_id) BETWEEN 1 AND 64", name="id_length"),
        CheckConstraint("char_length(sender) BETWEEN 3 AND 320", name="sender_length"),
        CheckConstraint("char_length(platform) BETWEEN 1 AND 40", name="platform_length"),
        CheckConstraint(_in("read_by", READ_BY), name="read_by_values"),
        CheckConstraint(_in("kind", READING_KINDS), name="kind_values"),
        CheckConstraint(_in("change", READING_CHANGES), name="change_values"),
        # only job emails change a job; an unsure or alert reading can only wait or be dismissed
        CheckConstraint(
            "kind IN ('confirmation', 'update') OR change IN ('none', 'waiting', 'dismissed')",
            name="change_only_confirmed",
        ),
        CheckConstraint("event IS NULL OR " + _in("event", EVENTS), name="event_values"),
        CheckConstraint(
            "reason IS NULL OR " + _in("reason", READING_REASONS), name="reason_values"
        ),
        CheckConstraint("change <> 'waiting' OR reason IS NOT NULL", name="waiting_has_reason"),
        CheckConstraint("jsonb_typeof(candidates) = 'array'", name="candidates_array"),
        CheckConstraint("jsonb_typeof(after) = 'object'", name="after_object"),
        CheckConstraint("char_length(subject) <= 200", name="subject_length"),
        CheckConstraint("char_length(subject_shape) <= 200", name="subject_shape_length"),
        CheckConstraint("round_number IS NULL OR round_number >= 1", name="round_number_positive"),
        CheckConstraint("account IS NULL OR " + _in("account", ROLES), name="account_values"),
        CheckConstraint("char_length(company) <= 120", name="company_length"),
        CheckConstraint("char_length(title) <= 200", name="title_length"),
        CheckConstraint("char_length(place) <= 200", name="place_length"),
        CheckConstraint("jsonb_typeof(before) = 'object'", name="before_object"),
        Index("ix_application_readings_job_id", "job_id"),
        Index(
            "ix_application_readings_unseen",
            "created_at",
            postgresql_where=text("seen_at IS NULL"),
        ),
    )

    mail_check_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.mail_checks.id", ondelete="SET NULL")
    )
    provider_message_id: Mapped[str] = mapped_column(Text)
    sender: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    platform: Mapped[str] = mapped_column(Text)
    read_by: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    place: Mapped[str | None] = mapped_column(Text)
    applied_on: Mapped[date | None] = mapped_column(Date)
    job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.jobs.id", ondelete="SET NULL")
    )
    change: Mapped[str] = mapped_column(Text)
    before: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    undo_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 007 (data-model.md): the event, why it waited, the key that catches a repeat, the subject
    # of a job email, and what the change set (for Undo)
    event: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    candidates: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    message_key: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text)
    subject_shape: Mapped[str | None] = mapped_column(Text)
    round_number: Mapped[int | None] = mapped_column(Integer)
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    after: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    account: Mapped[str | None] = mapped_column(Text)


class MailCorrectionRow(IdTimestampMixin, Base):
    """A correction the person made, remembered for the same sender and subject shape (007)."""

    __tablename__ = "mail_corrections"
    __table_args__ = (
        UniqueConstraint("sender", "subject_shape"),
        CheckConstraint("char_length(sender) BETWEEN 3 AND 320", name="sender_length"),
        CheckConstraint(
            "char_length(subject_shape) BETWEEN 1 AND 200", name="subject_shape_length"
        ),
        CheckConstraint(_in("answer", ("not_job", *EVENTS)), name="answer_values"),
        Index(
            "ix_mail_corrections_from_reading_id",
            "from_reading_id",
            postgresql_where=text("from_reading_id IS NOT NULL"),
        ),
    )

    sender: Mapped[str] = mapped_column(Text)
    subject_shape: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    from_reading_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.application_readings.id", ondelete="SET NULL")
    )
