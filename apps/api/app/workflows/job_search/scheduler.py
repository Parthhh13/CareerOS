"""APScheduler — daily job discovery (doc section 27)."""
from app.core.audit import audit
from app.core.logging import get_logger
from app.workflows.job_search.discovery import run_discovery
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

log = get_logger(__name__)

scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")


async def _scheduled_discovery() -> None:
    """Daily 8:30 AM IST discovery run + auto-enrich NEW jobs, audit-logged."""
    from app.core.logging import new_trace_id, set_trace_id

    set_trace_id(new_trace_id())
    log.info("scheduled_discovery_start")
    stats = await run_discovery()
    await audit.action(
        action="DISCOVERY_RUN",
        actor="scheduler",
        reason="Daily scheduled discovery (8:30 AM IST)",
        parameters={"trigger": "cron"},
        results={k: v for k, v in stats.items() if k != "errors"},
    )
    log.info("scheduled_discovery_complete", new_jobs=stats["new_jobs"])

    # auto-enrich NEW jobs (Sprint 4): JD analysis + fit scoring
    try:
        from app.database.models.user import User as _User
        from app.db.session import get_session_factory
        from app.workflows.job_search.intelligence import enrich_feed
        from sqlalchemy import select as _sel

        async with get_session_factory() as db:
            user = (await db.execute(_sel(_User).where(_User.username == "parth"))).scalar_one_or_none()
        if user:
            enrich_stats = await enrich_feed(user, statuses=["NEW"], limit=30)
            log.info("scheduled_enrich_complete", **{k: v for k, v in enrich_stats.items() if k != "results"})
    except Exception as e:  # noqa: BLE001
        log.warning("scheduled_enrich_failed", error=str(e))


def start_scheduler(schedule: str = "08:30") -> None:
    hour, minute = schedule.split(":")
    scheduler.add_job(
        _scheduled_discovery,
        CronTrigger(hour=int(hour), minute=int(minute)),
        id="daily_discovery",
        replace_existing=True,
    )
    scheduler.start()
    log.info("scheduler_started", daily_schedule=schedule)


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
