"""Job intelligence tables (doc sections 12, 13, 14, 15) — Sprint 4."""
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


class JobPolicy(Base):
    """Configurable job policy (doc section 15) — editable via UI/chat, not code."""

    __tablename__ = "job_policy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(64), index=True)  # target_roles, locations, salary, yoe, avoid
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(32), default="user")  # user | approved_proposal
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow
    )


class JDAnalysis(Base):
    """LLM analysis of one job description (doc section 12)."""

    __tablename__ = "jd_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    is_ai_role: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_confidence: Mapped[int] = mapped_column(Integer, default=0)  # 0-100
    role_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    must_have: Mapped[dict] = mapped_column(JSON, default=list)  # [{requirement, category, evidence_hint}]
    preferred: Mapped[dict] = mapped_column(JSON, default=list)
    hidden_priorities: Mapped[dict] = mapped_column(JSON, default=list)
    tech_stack: Mapped[dict] = mapped_column(JSON, default=list)
    seniority: Mapped[str | None] = mapped_column(String(64), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    yoe_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    yoe_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    interview_topics: Mapped[dict] = mapped_column(JSON, default=list)
    suspicious: Mapped[dict] = mapped_column(JSON, default=list)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")  # observability (doc section 47)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class JobScore(Base):
    """Fit score with per-dimension breakdown + explanation (doc sections 13, 14)."""

    __tablename__ = "job_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    overall: Mapped[int] = mapped_column(Integer)  # 0-100
    recommendation: Mapped[str] = mapped_column(String(16))  # STRONG | GOOD | MAYBE | PASS
    # deterministic dimensions
    dim_technical: Mapped[int] = mapped_column(Integer, default=0)
    dim_experience: Mapped[int] = mapped_column(Integer, default=0)
    dim_location: Mapped[int] = mapped_column(Integer, default=0)
    dim_salary: Mapped[int] = mapped_column(Integer, default=0)
    dim_domain: Mapped[int] = mapped_column(Integer, default=0)
    # llm-judged (evidence-grounded)
    llm_technical: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_used: Mapped[dict] = mapped_column(JSON, default=list)  # evidence ids used
    strengths: Mapped[dict] = mapped_column(JSON, default=list)  # [{text, evidence_id}]
    gaps: Mapped[dict] = mapped_column(JSON, default=list)  # [{text, hard: bool}]
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)  # explanation (doc section 14)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
