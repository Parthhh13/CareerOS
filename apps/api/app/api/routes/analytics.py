"""Analytics API (doc sections 35, 56) — metrics, strategy, weekly summary."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.learning.metrics import (
    compute_metrics,
    strategy_recommendations,
    weekly_summary,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/metrics")
async def metrics(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    """Conversion metrics (doc section 34)."""
    set_trace_id(new_trace_id())
    m = await compute_metrics(user.id, db)
    await audit.action("METRICS_COMPUTED", actor="user", user_id=user.id,
                       parameters={}, results={"applied": m["overview"]["applied"],
                                               "interview_rate": m["overview"]["interview_rate"]})
    return m


@router.get("/strategy")
async def strategy(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    """'Why am I not getting interviews?' — metrics + recommendations (doc section 35)."""
    set_trace_id(new_trace_id())
    m = await compute_metrics(user.id, db)
    recs = await strategy_recommendations(m)
    await audit.action("STRATEGY_ANALYZED", actor="user", user_id=user.id,
                       parameters={}, results={"recommendations": len(recs)})
    return {"metrics": m["overview"], "role_performance": m["role_performance"],
            "recommendations": recs}


@router.get("/weekly")
async def weekly(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    """Weekly summary (doc section 56)."""
    return await weekly_summary(user.id, db)
