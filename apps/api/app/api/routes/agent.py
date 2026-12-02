"""Agent run API (doc sections 37, 41): start background runs, poll status."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import get_trace_id, new_trace_id, set_trace_id
from app.database.models.audit import AgentEvent, AgentRun
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.runs import RUN_TYPES, start_background_run

router = APIRouter(prefix="/agent", tags=["agent"])


class RunRequest(BaseModel):
    type: str
    params: dict = {}


@router.post("/run")
async def start_run(
    req: RunRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Start a background agent run — returns run_id immediately (doc section 37)."""
    if req.type not in RUN_TYPES:
        raise HTTPException(400, f"Unknown run type. Valid: {', '.join(RUN_TYPES)}")
    set_trace_id(new_trace_id())
    run = AgentRun(
        trace_id=get_trace_id(),
        agent=req.type.split("_")[0],
        task=req.type,
        status="running",
        input_payload=req.params,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    start_background_run(run.id, req.type, req.params, user.id)
    await audit.action(
        action="AGENT_RUN_STARTED",
        actor="user",
        reason=f"Background run: {req.type}",
        parameters=req.params,
        results={"run_id": run.id},
        user_id=user.id,
    )
    return {"run_id": run.id, "status": "running", "type": req.type}


@router.get("/runs/{run_id}")
async def get_run(
    run_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Poll run status + events (doc section 37 live activity)."""
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    events = (
        await db.execute(select(AgentEvent).where(AgentEvent.run_id == run_id).order_by(AgentEvent.id))
    ).scalars().all()
    return {
        "run": {
            "id": run.id,
            "type": run.task,
            "status": run.status,
            "input": run.input_payload,
            "output": run.output_payload,
            "error": run.error,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
        "events": [{"agent": e.agent, "event": e.event, "detail": e.detail} for e in events],
    }


@router.get("/runs")
async def list_runs(
    limit: int = 10, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    runs = (
        await db.execute(select(AgentRun).order_by(AgentRun.id.desc()).limit(limit))
    ).scalars().all()
    return {
        "runs": [
            {"id": r.id, "type": r.task, "status": r.status, "error": r.error,
             "started_at": r.started_at.isoformat() if r.started_at else None}
            for r in runs
        ]
    }
