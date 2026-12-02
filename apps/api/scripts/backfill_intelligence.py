"""Backfill intelligence: seed policy + analyze/score all feed jobs.

Run: cd apps/api && PYTHONPATH=. uv run --project ../.. python -m scripts.backfill_intelligence
"""
import asyncio
import sys

from app.database.models.user import User
from app.db.session import dispose_engine, get_session_factory
from app.workflows.job_search.intelligence import enrich_feed, seed_default_policy
from sqlalchemy import select


async def main() -> None:
    factory = get_session_factory()
    async with factory() as db:
        user = (await db.execute(select(User).where(User.username == "parth"))).scalar_one_or_none()
        if user is None:
            print("user 'parth' not found")
            return
        await seed_default_policy(user, db, force=False)
        print("policy seeded")
    await dispose_engine()

    # enrich in batches (LLM-bound)
    total_stats = {"processed": 0, "scored": 0, "errors": 0}
    for batch in range(6):
        stats = await enrich_feed(user, statuses=["NEW", "ACTIVE"], limit=30)
        total_stats["processed"] += stats["processed"]
        total_stats["scored"] += stats["scored"]
        total_stats["errors"] += stats["errors"]
        print(f"batch {batch + 1}: processed={stats['processed']} scored={stats['scored']} errors={stats['errors']}")
        if stats["processed"] == 0:
            break
    print(f"TOTAL: {total_stats}")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
