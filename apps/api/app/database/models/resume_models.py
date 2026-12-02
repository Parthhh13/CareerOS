"""Resume version tables (doc sections 16, 17) — Sprint 6.

One immutable Master Resume; every tailored version saved immutably with diff.
"""
import datetime as dt

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class ResumeVersion(Base):
    """Immutable resume version — never overwritten, one row per application."""

    __tablename__ = "resume_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"), nullable=True, index=True)

    label: Mapped[str] = mapped_column(String(255))  # "master" | "amex_ai_engineer" etc
    is_master: Mapped[bool] = mapped_column(Boolean, default=False)

    # generation metadata
    plan: Mapped[dict] = mapped_column(JSON, default=dict)  # resume plan (doc section 16)
    evidence_used: Mapped[dict] = mapped_column(JSON, default=list)  # evidence ids grounding every bullet
    changes: Mapped[dict] = mapped_column(JSON, default=dict)  # diff vs master (doc section 17)
    fit_context: Mapped[dict] = mapped_column(JSON, default=dict)  # job title/company/summary snapshot
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")

    # rendered output
    file_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)  # rendered DOCX/PDF
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)  # structured resume content
    ats_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # ATS validation (doc section 16)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class CoverNote(Base):
    """Short job-specific cover note (doc section 18)."""

    __tablename__ = "cover_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"), nullable=True, index=True)
    resume_version_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id"), nullable=True)

    content: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(String(32), default="confident")
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
