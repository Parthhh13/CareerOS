"""Application CRM tables (doc sections 21, 29, 30, 46) — Sprint 7."""
import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class Application(Base):
    """Tracked application (doc section 29) — full lifecycle pipeline."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    resume_version_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id"), nullable=True)

    # denormalized display
    company_name: Mapped[str] = mapped_column(String(255), index=True)
    job_title: Mapped[str] = mapped_column(String(512))

    application_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="PREPARED", index=True
    )  # PREPARED | APPROVED | APPLIED | SCREENING | INTERVIEW | TECHNICAL | HR | OFFER | ACCEPTED | REJECTED | CLOSED
    manual_apply: Mapped[bool] = mapped_column(Boolean, default=True)  # user clicks the link (doc section 55 philosophy)

    applied_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    followup_next_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    followup_count: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    submitted_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # idempotency (doc section 46)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow
    )


class ApplicationAnswer(Base):
    """Per-application answers w/ confidence gates (doc sections 19, 20)."""

    __tablename__ = "application_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    question: Mapped[str] = mapped_column(String(512))
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)  # answer_bank | candidate_profile | user | UNKNOWN
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    needs_input: Mapped[bool] = mapped_column(Boolean, default=False, index=True)  # confidence gate (doc section 20)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


Index("ix_applications_user_status", Application.user_id, Application.status)
