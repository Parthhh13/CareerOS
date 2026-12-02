"""Job discovery tables (doc sections 9, 10, 11, 29, 39) — Sprint 3."""
import datetime as dt

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class Company(Base):
    """Watchlist + company registry with normalized aliases for dedup."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)  # canonical name
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)  # lowercase, stripped
    aliases: Mapped[dict] = mapped_column(JSON, default=list)  # alternative spellings
    tier: Mapped[str] = mapped_column(String(32), default="startup")  # mnc | startup | other
    ats: Mapped[str | None] = mapped_column(String(32), nullable=True)  # greenhouse | lever | ashby | workday
    ats_board_id: Mapped[str | None] = mapped_column(String(255), nullable=True)  # board slug/tenant
    accessible: Mapped[bool] = mapped_column(Boolean, default=True)
    last_probed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class Job(Base):
    """Canonical job — one row per real-world posting, all sources merged (doc section 11)."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True, index=True)
    company_name: Mapped[str] = mapped_column(String(255), index=True)  # denormalized for display
    company_normalized: Mapped[str] = mapped_column(String(255), index=True)

    title: Mapped[str] = mapped_column(String(512))
    title_normalized: Mapped[str] = mapped_column(String(512), index=True)

    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location_normalized: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, default=False)

    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)  # annual, LPA-normalized
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    salary_raw: Mapped[str | None] = mapped_column(String(255), nullable=True)

    employment: Mapped[str | None] = mapped_column(String(64), nullable=True)  # full_time etc.
    experience_required: Mapped[str | None] = mapped_column(String(64), nullable=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # richest description
    skills: Mapped[dict] = mapped_column(JSON, default=list)

    application_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    posted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    applicants_count: Mapped[int | None] = mapped_column(Integer, nullable=True)  # rarely exposed by public APIs
    deadline: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)  # NEW | ACTIVE | ARCHIVED | CLOSED
    ai_relevant: Mapped[bool] = mapped_column(Boolean, default=False, index=True)  # JD-level AI gate
    yoe_required: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)  # min years from JD
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)  # dedup hash
    embedding = mapped_column(Vector(1024), nullable=True)  # title+description embedding for semantic dedup

    first_discovered_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    last_seen_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class JobSource(Base):
    """Every source reference preserved under the canonical job (doc section 11)."""

    __tablename__ = "job_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    source: Mapped[str] = mapped_column(String(64))  # greenhouse | lever | ashby | workday | company_page | manual
    source_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    first_seen_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    last_seen_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


Index("ix_jobs_fingerprint_company", Job.fingerprint, Job.company_normalized)
