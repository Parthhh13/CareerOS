"""Background agent run system (doc sections 26, 37, 47).

POST /agent/run returns a run_id immediately; work executes in the background
and the UI polls status — no blocking browser requests on slow LLM calls.
"""
import asyncio
from datetime import UTC

from app.core.logging import get_logger, get_trace_id
from app.database.models.intelligence import JobScore
from app.database.models.jobs import Job
from app.database.models.user import User
from app.db.session import dispose_engine, get_session_factory
from sqlalchemy import select

log = get_logger(__name__)

# in-process task registry: run_id -> asyncio.Task
_tasks: dict[int, asyncio.Task] = {}


async def _set_run_status(run_id: int, status: str, output: dict | None = None, error: str | None = None) -> None:

    factory = get_session_factory()
    async with factory() as db:
        from app.database.models.audit import AgentRun

        run = await db.get(AgentRun, run_id)
        if run is None:
            return
        run.status = status
        if output is not None:
            run.output_payload = output
        if error is not None:
            run.error = error
        if status in ("completed", "failed", "interrupted"):
            from datetime import datetime

            run.finished_at = datetime.now(UTC)
        await db.commit()


async def _add_event(run_id: int, agent: str, event: str, detail: dict | None = None) -> None:
    factory = get_session_factory()
    async with factory() as db:
        db.execute = db.execute
        from app.database.models.audit import AgentEvent

        db.add(AgentEvent(run_id=run_id, trace_id=get_trace_id(), agent=agent, event=event, detail=detail or {}))
        await db.commit()


async def _execute_run(run_id: int, run_type: str, params: dict, user_id: int) -> None:
    """Execute the run's work, updating status/events as it goes (doc section 37)."""
    try:
        factory = get_session_factory()
        async with factory() as db:
            user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None:
            await _set_run_status(run_id, "failed", error="User not found")
            return

        if run_type == "enrich_feed":
            from app.workflows.job_search.intelligence import enrich_feed

            await _add_event(run_id, "analyst", "enrich_started", {"limit": params.get("limit", 40)})
            stats = await enrich_feed(user, statuses=params.get("statuses"), limit=params.get("limit", 40))
            scored = stats.get("scored", 0)
            await _add_event(run_id, "analyst", "enrich_complete", {"scored": scored})
            await _set_run_status(
                run_id,
                "completed",
                output={
                    "message": f"Analyzed {stats.get('processed', 0)} jobs — {scored} scored.",
                    "processed": stats.get("processed", 0),
                    "scored": scored,
                    "errors": stats.get("errors", 0),
                },
            )

        elif run_type == "discover":
            from app.workflows.job_search.discovery import run_discovery

            await _add_event(run_id, "hunter", "discover_started", {})
            stats = await run_discovery(company_names=params.get("companies"), use_mock=params.get("use_mock", False))
            await _add_event(run_id, "hunter", "discover_complete", {"new_jobs": stats.get("new_jobs", 0)})
            await _set_run_status(
                run_id,
                "completed",
                output={
                    "message": (
                        f"{stats.get('companies_scanned', 0)} companies scanned, "
                        f"{stats.get('jobs_found', 0)} jobs found, "
                        f"{stats.get('duplicates_merged', 0)} duplicates merged, "
                        f"{stats.get('new_jobs', 0)} new."
                    ),
                    **{k: v for k, v in stats.items() if k != "errors"},
                },
            )

        elif run_type == "score_all":
            from app.workflows.job_search.intelligence import enrich_feed

            await _add_event(run_id, "matcher", "score_all_started", {"force": params.get("force", False)})
            stats = await enrich_feed(user, statuses=["NEW", "ACTIVE"], limit=params.get("limit", 60), force=params.get("force", False))
            await _add_event(run_id, "matcher", "score_all_complete", {"scored": stats.get("scored", 0)})
            await _set_run_status(
                run_id,
                "completed",
                output={"message": f"Scored {stats.get('scored', 0)} jobs.", "scored": stats.get("scored", 0)},
            )

        elif run_type == "strong_matches":
            """Read-only rollup of STRONG/GOOD matches."""
            factory2 = get_session_factory()
            async with factory2 as db:
                rows = (
                    await db.execute(
                        select(Job.company_name, Job.title, JobScore.overall, JobScore.recommendation, Job.id)
                        .join(JobScore, JobScore.job_id == Job.id)
                        .where(
                            JobScore.user_id == user_id,
                            JobScore.recommendation.in_(["STRONG", "GOOD"]),
                        )
                        .order_by(JobScore.overall.desc())
                        .limit(10)
                    )
                ).all()
            matches = [
                {"job_id": r[4], "company": r[0], "title": r[1], "score": r[2], "recommendation": r[3]}
                for r in rows
            ]
            await _set_run_status(
                run_id,
                "completed",
                output={"message": f"{len(matches)} strong/good matches.", "matches": matches},
            )

        else:
            await _set_run_status(run_id, "failed", error=f"Unknown run type: {run_type}")

    except Exception as e:  # noqa: BLE001 — run failures must be visible (doc section 45)
        log.error("run_failed", run_id=run_id, error=str(e))
        await _set_run_status(run_id, "failed", error=str(e)[:500])


def _run_in_new_loop(run_id: int, run_type: str, params: dict, user_id: int) -> None:
    """Execute in a private event loop (safe from a thread)."""
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_execute_run(run_id, run_type, params, user_id))
    finally:
        loop.close()
        # dispose the engine created in this loop
        asyncio.run(dispose_engine())


def start_background_run(run_id: int, run_type: str, params: dict, user_id: int) -> None:
    """Kick off a run in a background thread with its own event loop."""
    import threading

    t = threading.Thread(target=_run_in_new_loop, args=(run_id, run_type, params, user_id), daemon=True)
    _tasks[run_id] = t  # tracked; replaced by thread handle
    t.start()


RUN_TYPES = ["enrich_feed", "discover", "score_all", "strong_matches"]
