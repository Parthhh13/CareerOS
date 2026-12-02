"""Job discovery pipeline (doc sections 9, 10, 11, 27, 46).

fetch → normalize → dedup → store → audit. Idempotent: re-runs never duplicate.
"""
from datetime import UTC, datetime, timedelta

from app.adapters.ashby import AshbySource
from app.adapters.base import RawJob
from app.adapters.greenhouse import GreenhouseSource
from app.adapters.lever import LeverSource
from app.adapters.smartrecruiters import SmartRecruitersSource
from app.adapters.workday import WorkdaySource
from app.core.logging import get_logger
from app.database.models.jobs import Company, Job
from app.db.session import get_session_factory
from app.intelligence.extraction.normalize import (
    extract_experience_requirement,
    extract_skills,
    is_ai_relevant,
    is_applicable_experience,
    normalize_company,
    normalize_location,
    normalize_salary,
    normalize_title,
    parse_relative_posted,
)
from app.intelligence.ranking.dedup import compute_fingerprint, find_duplicate, merge_source_ref
from sqlalchemy import select
from sqlalchemy import text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

ADAPTERS = {
    "greenhouse": GreenhouseSource(),
    "lever": LeverSource(),
    "ashby": AshbySource(),
    "workday": WorkdaySource(),
    "smartrecruiters": SmartRecruitersSource(),
}

# Freshness policy (doc section 28 + user decisions)
NEW_WINDOW_DAYS = 7       # NEW badge
FRESH_WINDOW_DAYS = 30    # older still-open postings -> ARCHIVED


async def probe_ats(company: Company) -> Company:
    """Auto-detect which ATS serves this company (greenhouse -> lever -> ashby -> workday)."""
    if company.ats and company.ats_board_id and company.accessible:
        return company  # already known

    candidates = [
        ("greenhouse", company.normalized_name.replace(" ", "")),
        ("lever", company.normalized_name.replace(" ", "")),
        ("ashby", company.normalized_name.replace(" ", "")),
        ("smartrecruiters", company.normalized_name.replace(" ", "")),
    ]
    for ats_name, board_id in candidates:
        adapter = ADAPTERS[ats_name]
        if await adapter.detect(board_id):
            company.ats = ats_name
            company.ats_board_id = board_id
            company.accessible = True
            company.last_probed_at = datetime.now(UTC)
            return company

    company.accessible = False
    company.last_probed_at = datetime.now(UTC)
    return company


async def canonicalize(raw: RawJob, db: AsyncSession) -> tuple[Job, bool]:
    """RawJob -> canonical Job row (new or merged). Returns (job, is_new)."""
    company_norm = normalize_company(raw.company)
    title_norm = normalize_title(raw.title)
    loc_norm = normalize_location(raw.location)
    salary_min, salary_max, currency = normalize_salary(raw)

    posted_at = raw.posted_at
    if isinstance(posted_at, str):
        posted_at = parse_relative_posted(posted_at)
    if posted_at is None and raw.source == "workday":
        posted_at = parse_relative_posted(raw.salary_raw)  # workday adapter stashes locationsText

    fingerprint = compute_fingerprint(company_norm, title_norm, loc_norm)

    description = raw.description
    existing = await find_duplicate(db, fingerprint, company_norm, title_norm, description)

    # JD-level gates (user requirements): AI-relevant only, experience ceiling
    ai_ok = is_ai_relevant(raw.title, description)
    yoe = extract_experience_requirement(f"{raw.title}. {description or ''} {raw.experience_required or ''}")
    yoe_ok = is_applicable_experience(yoe)
    # irrelevant jobs are stored but flagged ARCHIVED_NOT_AI (searchable, not in feed)
    if not ai_ok:
        status = "NOT_AI"
    elif not yoe_ok:
        status = "YOE_HIGH"

    now = datetime.now(UTC)
    if existing:
        # update last_seen, enrich missing fields, preserve all source refs
        existing.last_seen_at = now
        if not existing.description and description:
            existing.description = description
        if existing.salary_min is None and salary_min:
            existing.salary_min, existing.salary_max, existing.salary_currency = salary_min, salary_max, currency
        if raw.posted_at and existing.posted_at is None:
            existing.posted_at = posted_at
        if not existing.ai_relevant and ai_ok:
            existing.ai_relevant = ai_ok
        if existing.yoe_required is None and yoe is not None:
            existing.yoe_required = yoe
        await merge_source_ref(db, existing.id, raw.source, raw.source_job_id, raw.application_url or existing.application_url)
        return existing, False

    if ai_ok and yoe_ok:
        status = "NEW" if (posted_at is None or (now - posted_at).days <= NEW_WINDOW_DAYS) else "ACTIVE"
        if posted_at and (now - posted_at).days > FRESH_WINDOW_DAYS:
            status = "ARCHIVED"

    job = Job(
        company_id=None,
        company_name=raw.company[:250],
        company_normalized=company_norm[:250],
        title=raw.title[:500],
        title_normalized=title_norm[:500],
        location=(raw.location or "")[:250] or None,
        location_normalized=loc_norm[:250] if loc_norm else None,
        is_remote=raw.is_remote or loc_norm == "remote",
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=currency,
        salary_raw=(raw.salary_raw or "")[:250] or None,
        employment=(raw.employment or "")[:60] or None,
        description=description,
        skills=sorted(set(extract_skills(description) + [s.lower() for s in raw.skills])),
        application_url=(raw.application_url or "")[:1000] or None,
        posted_at=posted_at,
        applicants_count=raw.applicants_count,
        status=status,
        ai_relevant=ai_ok,
        yoe_required=yoe,
        fingerprint=fingerprint,
    )
    db.add(job)
    await db.flush()
    await merge_source_ref(db, job.id, raw.source, raw.source_job_id, raw.application_url)
    return job, True


async def refresh_statuses(db: AsyncSession) -> None:
    """Age jobs by posted_at: NEW (<=7d) -> ACTIVE (>7d) -> ARCHIVED (>30d).

    Only touches AI-relevant jobs (NOT_AI / YOE_HIGH gates are permanent flags).
    """
    now = datetime.now(UTC)
    await db.execute(
        text_update(
            "UPDATE jobs SET status = 'ACTIVE' WHERE status = 'NEW' AND ai_relevant = true AND posted_at < :cutoff"
        ),
        {"cutoff": now - timedelta(days=NEW_WINDOW_DAYS)},
    )
    await db.execute(
        text_update(
            "UPDATE jobs SET status = 'ARCHIVED' WHERE status IN ('NEW','ACTIVE') AND ai_relevant = true AND posted_at < :cutoff"
        ),
        {"cutoff": now - timedelta(days=FRESH_WINDOW_DAYS)},
    )


def text_update(sql: str):
    return sql_text(sql)


async def run_discovery(company_names: list[str] | None = None, use_mock: bool = False) -> dict:
    """Full discovery run. Returns stats for live activity display (doc section 37)."""
    factory = get_session_factory()
    stats = {
        "companies_scanned": 0,
        "sources_fetched": 0,
        "jobs_found": 0,
        "duplicates_merged": 0,
        "new_jobs": 0,
        "inaccessible": 0,
        "errors": [],
    }

    async with factory() as db:
        query = select(Company).where(Company.accessible == True)
        if company_names:
            query = query.where(Company.name.in_(company_names))
        companies = (await db.execute(query)).scalars().all()
        stats["companies_scanned"] = len(companies)

        for company in companies:
            try:
                if use_mock:
                    raw_jobs = await ADAPTERS["mock"].fetch_company("all") if company.name == "MockCo" else []
                    if raw_jobs:
                        stats["sources_fetched"] += 1
                else:
                    company = await probe_ats(company)
                    if not company.ats:
                        stats["inaccessible"] += 1
                        continue
                    adapter = ADAPTERS[company.ats]
                    raw_jobs = await adapter.fetch_company(company.ats_board_id)
                    if raw_jobs:
                        stats["sources_fetched"] += 1

                stats["jobs_found"] += len(raw_jobs)
                for raw in raw_jobs:
                    job, is_new = await canonicalize(raw, db)
                    if is_new:
                        stats["new_jobs"] += 1
                    else:
                        stats["duplicates_merged"] += 1
            except Exception as e:  # noqa: BLE001 — never silently fail (doc section 45)
                log.warning("discovery_company_failed", company=company.name, error=str(e))
                stats["errors"].append({"company": company.name, "error": str(e)[:200]})

        await refresh_statuses(db)
        await db.commit()

    log.info("discovery_complete", **{k: v for k, v in stats.items() if k != "errors"})
    return stats
