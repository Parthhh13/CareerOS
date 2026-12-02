"""Dedup integration tests — critical invariants (doc sections 11, 46).

1. Same job on 3 sources -> 1 canonical job, 3 source refs
2. Run discovery twice -> no duplicates (idempotency)
"""
from datetime import UTC, datetime, timedelta

from app.adapters.base import RawJob
from app.database.models.jobs import Job, JobSource
from app.db.session import dispose_engine, get_session_factory
from app.workflows.job_search.discovery import canonicalize


def _raw(source: str, job_id: str, company="American Express", title="AI Engineer",
         location="Gurugram, India", description="Production LLM systems. Python, RAG."):
    return RawJob(
        source=source, company=company, title=title, location=location,
        description=description, application_url=f"https://example.com/{job_id}",
        posted_at=datetime.now(UTC) - timedelta(days=1), source_job_id=job_id,
        experience_required=None,
    )


async def test_three_sources_one_canonical_job(patch_db):
    """Same posting on 3 sources merges into 1 job with 3 source refs."""
    factory = get_session_factory()
    async with factory() as db:
        j1, new1 = await canonicalize(_raw("greenhouse", "gh1"), db)
        await db.commit()
        j2, new2 = await canonicalize(_raw("lever", "lv1"), db)
        await db.commit()
        j3, new3 = await canonicalize(_raw("ashby", "as1"), db)
        await db.commit()

        assert new1 is True
        assert j2.id == j1.id and new2 is False  # merged into canonical
        assert j3.id == j1.id and new3 is False

        sources = (await db.execute(
            __import__("sqlalchemy").select(JobSource).where(JobSource.job_id == j1.id)
        )).scalars().all()
        assert {s.source for s in sources} == {"greenhouse", "lever", "ashby"}
    await dispose_engine()


async def test_idempotent_rerun(patch_db):
    """Re-canonicalizing the same job never duplicates (doc section 46)."""
    factory = get_session_factory()
    async with factory() as db:
        job_a, new_a = await canonicalize(_raw("mock", "dupA", title="ML Engineer Unique"), db)
        await db.commit()
        job_b, new_b = await canonicalize(_raw("mock", "dupA", title="ML Engineer Unique"), db)
        await db.commit()
        job_c, new_c = await canonicalize(_raw("mock", "dupA-other-id", title="ML Engineer Unique"), db)
        await db.commit()

        assert new_a is True
        assert job_b.id == job_a.id and new_b is False
        assert job_c.id == job_a.id and new_c is False

        count = len((await db.execute(
            __import__("sqlalchemy").select(Job).where(
                Job.company_normalized == "american express",
                Job.title_normalized == "ML Engineer",
            )
        )).scalars().all())
        assert count == 1
    await dispose_engine()


async def test_status_by_posted_age(patch_db):
    """NEW <= 7d, ACTIVE <= 30d, ARCHIVED > 30d (user decisions)."""

    factory = get_session_factory()
    async with factory() as db:
        recent = _raw("mock", "age1", title="AI Engineer Fresh")
        recent.posted_at = datetime.now(UTC) - timedelta(days=2)
        j1, _ = await canonicalize(recent, db)

        old = _raw("mock", "age2", title="ML Engineer Old",
                   location="Bangalore, India", description="Different role entirely.")
        old.posted_at = datetime.now(UTC) - timedelta(days=45)
        j2, _ = await canonicalize(old, db)

        assert j1.status == "NEW"
        assert j2.status == "ARCHIVED"
    await dispose_engine()
