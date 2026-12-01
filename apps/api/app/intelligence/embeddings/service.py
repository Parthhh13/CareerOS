"""Embeddings — pgvector semantic search over the Evidence Bank (doc sections 7, 39)."""
from app.core.logging import get_logger
from app.core.models import LLMClient, LLMError, ModelRouter
from sqlalchemy import select
from sqlalchemy import text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts via the configured EMBEDDING_MODEL."""
    client = LLMClient(ModelRouter().embedding_config)
    return await client.embed(texts)


async def embed_evidence(user_id: int, evidence_id: int, db: AsyncSession) -> bool:
    """Embed a single evidence row and store the vector. Returns success."""
    from app.database.models.career import Evidence

    row = (
        await db.execute(select(Evidence).where(Evidence.user_id == user_id, Evidence.id == evidence_id))
    ).scalar_one_or_none()
    if row is None:
        return False
    text = f"{row.skill}: {row.evidence} | context: {row.context or ''} | keywords: {', '.join(row.keywords or [])}"
    try:
        vector = (await embed_texts([text]))[0]
    except LLMError as e:
        log.warning("evidence_embed_failed", evidence_id=evidence_id, error=str(e))
        return False
    await db.execute(
        sql_text("UPDATE evidence SET embedding = :vec WHERE id = :id"),
        {"vec": str(vector), "id": evidence_id},
    )
    await db.commit()
    return True


async def search_evidence(user_id: int, query: str, db: AsyncSession, limit: int = 8) -> list[dict]:
    """Semantic search over the user's Evidence Bank via cosine distance."""

    try:
        query_vec = (await embed_texts([query]))[0]
    except LLMError as e:
        log.warning("evidence_search_embed_failed", error=str(e))
        return []

    sql = sql_text(
        """
        SELECT id, skill, evidence, project, context, proficiency, keywords,
               confidence, verified,
               1 - (embedding <=> :vec) AS similarity
        FROM evidence
        WHERE user_id = :uid AND embedding IS NOT NULL
        ORDER BY embedding <=> :vec
        LIMIT :limit
        """
    )
    rows = (
        await db.execute(sql, {"vec": str(query_vec), "uid": user_id, "limit": limit})
    ).mappings().all()
    return [dict(r) for r in rows]
