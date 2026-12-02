"""Backfill AI relevance + YOE gates onto existing jobs, then re-run discovery.

Run: cd apps/api && PYTHONPATH=. uv run --project ../.. python -m scripts.backfill_gates
"""
import asyncio
import sys

from app.database.models.jobs import Job
from app.db.session import dispose_engine, get_session_factory
from app.intelligence.extraction.normalize import (
    extract_experience_requirement,
    is_ai_relevant,
    is_applicable_experience,
)
from sqlalchemy import select
from sqlalchemy import text as sql_text


async def backfill() -> None:
    factory = get_session_factory()
    async with factory() as db:
        jobs = (await db.execute(select(Job))).scalars().all()
        updated = {"ai": 0, "yoe": 0, "not_ai": 0, "yoe_high": 0}
        for j in jobs:
            ai_ok = is_ai_relevant(j.title, j.description)
            yoe = extract_experience_requirement(f"{j.title}. {j.description or ''}")
            j.ai_relevant = ai_ok
            if yoe is not None:
                j.yoe_required = yoe
                updated["yoe"] += 1
            if not ai_ok:
                updated["not_ai"] += 1
                if j.status in ("NEW", "ACTIVE"):
                    j.status = "NOT_AI"
            elif not is_applicable_experience(yoe):
                updated["yoe_high"] += 1
                if j.status in ("NEW", "ACTIVE"):
                    j.status = "YOE_HIGH"
            else:
                updated["ai"] += 1
        await db.commit()
        print(f"backfilled {len(jobs)} jobs: {updated}")

        # indexes for new columns
        await db.execute(sql_text("CREATE INDEX IF NOT EXISTS ix_jobs_ai_relevant ON jobs (ai_relevant)"))
        await db.execute(sql_text("CREATE INDEX IF NOT EXISTS ix_jobs_yoe_required ON jobs (yoe_required)"))
        await db.commit()
    await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(backfill()))
