"""Deduplication (doc section 11): deterministic + semantic, source refs merged."""
import hashlib

from app.database.models.jobs import Job, JobSource
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def compute_fingerprint(company_normalized: str, title_normalized: str, location_normalized: str | None) -> str:
    """Deterministic dedup key: company + normalized title + location."""
    key = f"{company_normalized}|{title_normalized}|{location_normalized or 'any'}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def content_similarity(a: str | None, b: str | None) -> float:
    """Cheap token-overlap similarity for description comparison."""
    if not a or not b:
        return 0.0
    ta = set(a.lower().split())
    tb = set(b.lower().split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


async def find_duplicate(
    db: AsyncSession,
    fingerprint: str,
    company_normalized: str,
    title_normalized: str,
    description: str | None,
    embedding: list[float] | None = None,
    semantic_threshold: float = 0.82,
) -> Job | None:
    """Find an existing canonical job matching this posting.

    Order:
    1. exact fingerprint (company+title+location)
    2. same company + same normalized title + high description similarity
    3. same company + high embedding cosine similarity (if embeddings present)
    """
    # 1. fingerprint
    row = (
        await db.execute(select(Job).where(Job.fingerprint == fingerprint))
    ).scalar_one_or_none()
    if row:
        return row

    # 2. company + title, description similarity
    candidates = (
        await db.execute(
            select(Job).where(
                Job.company_normalized == company_normalized,
                Job.title_normalized == title_normalized,
            )
        )
    ).scalars().all()
    for cand in candidates:
        if content_similarity(cand.description, description) >= semantic_threshold:
            return cand

    # 3. embedding cosine (pgvector) — same company, close title+description
    if embedding is not None:
        from sqlalchemy import text as sql_text

        rows = (
            await db.execute(
                sql_text(
                    """
                    SELECT id, 1 - (embedding <=> :vec) AS sim
                    FROM jobs
                    WHERE company_normalized = :co AND embedding IS NOT NULL
                      AND 1 - (embedding <=> :vec) >= :threshold
                    ORDER BY embedding <=> :vec
                    LIMIT 1
                    """
                ),
                {"vec": str(embedding), "co": company_normalized, "threshold": semantic_threshold},
            )
        ).mappings().first()
        if rows:
            return await db.get(Job, rows["id"])

    return None


async def merge_source_ref(db: AsyncSession, job_id: int, source: str, source_job_id: str | None, url: str | None) -> None:
    """Attach a source reference to a canonical job (doc section 11: preserve ALL refs)."""
    existing = (
        await db.execute(
            select(JobSource).where(
                JobSource.job_id == job_id,
                JobSource.source == source,
                JobSource.source_job_id == (source_job_id or ""),
            )
        )
    ).scalar_one_or_none()
    if existing:
        from datetime import UTC, datetime

        existing.last_seen_at = datetime.now(UTC)
    else:
        db.add(JobSource(job_id=job_id, source=source, source_job_id=source_job_id, url=url))
