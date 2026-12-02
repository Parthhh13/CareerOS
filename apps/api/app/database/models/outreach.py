"""Outreach tables (doc sections 30, 31) — Sprint 8."""
import datetime as dt

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class Contact(Base):
    """Recruiter/contact records (doc section 30)."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company_normalized: Mapped[str] = mapped_column(String(255), index=True)
    company_name: Mapped[str] = mapped_column(String(255))

    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str | None] = mapped_column(String(128), nullable=True)  # recruiter, TA, hiring manager
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    relationship: Mapped[str | None] = mapped_column(String(64), nullable=True)  # existing | new | unknown
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class Outreach(Base):
    """Outreach messages w/ human review gate (doc sections 30, 31)."""

    __tablename__ = "outreach"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"), nullable=True, index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"), nullable=True)

    channel: Mapped[str] = mapped_column(String(32), default="email")  # email | linkedin_manual | other
    subject: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(String(32), default="confident")

    status: Mapped[str] = mapped_column(
        String(32), default="DRAFTED", index=True
    )  # DRAFTED | APPROVED | SENT | REPLIED | CLOSED
    sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replied_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    followup_of: Mapped[int | None] = mapped_column(Integer, nullable=True)  # previous outreach id
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


Index("ix_outreach_user_status", Outreach.user_id, Outreach.status)
