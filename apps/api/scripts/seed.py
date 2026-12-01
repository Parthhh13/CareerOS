"""Seed script — creates the primary user account and pgvector index.

Run: cd apps/api && PYTHONPATH=. uv run --project ../.. python -m scripts.seed
"""
import asyncio
import sys

from app.core.auth import hash_password
from app.database.models.user import User
from app.db.session import get_session_factory
from sqlalchemy import select
from sqlalchemy import text as sql_text


async def seed() -> None:
    factory = get_session_factory()
    async with factory() as db:
        # pgvector index for evidence similarity search
        await db.execute(
            sql_text(
                "CREATE INDEX IF NOT EXISTS ix_evidence_embedding ON evidence USING hnsw (embedding vector_cosine_ops)"
            )
        )

        existing = (await db.execute(select(User).where(User.username == "parth"))).scalar_one_or_none()
        if existing:
            print(f"user 'parth' already exists (id={existing.id})")
        else:
            user = User(username="parth", password_hash=hash_password("careeros"), full_name="Parth Pahwa")
            db.add(user)
            await db.commit()
            print(f"created user 'parth' (id={user.id}) password: careeros")

    await get_engine_dispose()


async def get_engine_dispose() -> None:
    from app.db.session import dispose_engine

    await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(seed()))
