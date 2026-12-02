"""Learning system (doc sections 34, 35, 56) — conversion metrics + strategy.

Tracks interview conversion by role/location/source/salary band, resume
performance, and proposes strategy changes — proposals require user approval
(doc section 34: no automatic major strategy changes).
"""
from app.core.logging import get_logger
from app.database.models.applications import Application
from app.database.models.jobs import Job
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)


async def compute_metrics(user_id: int, db: AsyncSession) -> dict:
    """Aggregate conversion metrics (doc section 34)."""
    apps = (
        await db.execute(
            select(Application, Job).join(Job, Job.id == Application.job_id).where(Application.user_id == user_id)
        )
    ).all()

    total = len(apps)
    applied = [row for row in apps if row[0].applied_at is not None]
    interviews = [row for row in apps if row[0].status in ("INTERVIEW", "TECHNICAL", "HR", "OFFER", "ACCEPTED")]
    offers = [row for row in apps if row[0].status in ("OFFER", "ACCEPTED")]
    rejected = [row for row in apps if row[0].status == "REJECTED"]

    def rate(subset: list) -> float:
        return round(100 * len(subset) / len(applied), 1) if applied else 0.0

    # role performance (doc section 34 example)
    by_role: dict[str, dict] = {}
    for app, job in applied:
        role = job.title_normalized or job.title
        by_role.setdefault(role, {"applied": 0, "interviews": 0})
        by_role[role]["applied"] += 1
        if app.status in ("INTERVIEW", "TECHNICAL", "HR", "OFFER", "ACCEPTED"):
            by_role[role]["interviews"] += 1
    role_performance = [
        {"role": r, "applied": v["applied"], "interviews": v["interviews"],
         "rate": round(100 * v["interviews"] / v["applied"], 1) if v["applied"] else 0.0}
        for role, r in [(k, v) for k, v in by_role.items()]
        for r in [role]
    ]
    role_performance.sort(key=lambda x: x["rate"], reverse=True)

    # location performance
    by_loc: dict[str, dict] = {}
    for app, job in applied:
        loc = job.location_normalized or "unknown"
        by_loc.setdefault(loc, {"applied": 0, "interviews": 0})
        by_loc[loc]["applied"] += 1
        if app.status in ("INTERVIEW", "TECHNICAL", "HR", "OFFER", "ACCEPTED"):
            by_loc[loc]["interviews"] += 1
    location_performance = [
        {"location": loc, "applied": v["applied"], "interviews": v["interviews"],
         "rate": round(100 * v["interviews"] / v["applied"], 1) if v["applied"] else 0.0}
        for loc, v in sorted(by_loc.items(), key=lambda kv: -kv[1]["applied"])
    ]

    # resume performance: tailored vs not
    tailored_apps = [row for row in applied if row[0].resume_version_id is not None]
    untailored = [row for row in applied if row[0].resume_version_id is None]

    def iv_rate(rows):
        iv = [r for r in rows if r[0].status in ("INTERVIEW", "TECHNICAL", "HR", "OFFER", "ACCEPTED")]
        return round(100 * len(iv) / len(rows), 1) if rows else None

    return {
        "overview": {
            "applications": total,
            "applied": len(applied),
            "interviews": len(interviews),
            "offers": len(offers),
            "rejections": len(rejected),
            "interview_rate": rate(interviews),
            "offer_rate": rate(offers),
            "rejection_rate": round(100 * len(rejected) / len(applied), 1) if applied else 0.0,
        },
        "role_performance": role_performance[:8],
        "location_performance": location_performance[:6],
        "resume_performance": {
            "tailored": {"count": len(tailored_apps), "interview_rate": iv_rate(tailored_apps)},
            "untailored": {"count": len(untailored), "interview_rate": iv_rate(untailored)},
        },
    }


def strategy_recommendations(metrics: dict) -> list[dict]:
    """Rule-based strategy proposals from metrics (doc section 35) — approval-gated upstream."""
    recs = []
    roles = metrics.get("role_performance", [])

    # best-converting role with enough sample
    strong_roles = [r for r in roles if r["applied"] >= 3 and r["rate"] >= 15]
    if strong_roles:
        best = strong_roles[0]
        recs.append({
            "type": "role_priority",
            "recommendation": f"Increase search priority for '{best['role']}' — {best['rate']}% interview rate across {best['applied']} applications.",
            "confidence": min(90, 50 + best["rate"]),
        })

    # weak roles
    weak_roles = [r for r in roles if r["applied"] >= 3 and r["rate"] < 5]
    if weak_roles:
        worst = weak_roles[-1]
        recs.append({
            "type": "role_depriority",
            "recommendation": f"Reduce priority for '{worst['role']}' — only {worst['rate']}% interview rate across {worst['applied']} applications.",
            "confidence": 65,
        })

    # tailored vs untailored
    rp = metrics.get("resume_performance", {})
    t, u = rp.get("tailored", {}), rp.get("untailored", {})
    if t.get("interview_rate") is not None and u.get("interview_rate") is not None:
        if t["interview_rate"] > u["interview_rate"]:
            recs.append({
                "type": "resume_version",
                "recommendation": f"Tailored resumes convert at {t['interview_rate']}% vs {u['interview_rate']}% untailored — always tailor before applying.",
                "confidence": 80,
            })

    # high rejection rate
    overview = metrics.get("overview", {})
    if overview.get("applied", 0) >= 10 and overview.get("rejection_rate", 0) > 50:
        recs.append({
            "type": "fit_threshold",
            "recommendation": f"Rejection rate is {overview['rejection_rate']}% — consider raising your apply threshold to 70+ fit.",
            "confidence": 70,
        })

    if not recs:
        recs.append({
            "type": "insufficient_data",
            "recommendation": "Not enough outcome data yet — apply to more roles and record outcomes; recommendations improve with volume.",
            "confidence": 30,
        })
    return recs


async def weekly_summary(user_id: int, db: AsyncSession) -> dict:
    """Weekly job-search summary (doc section 56)."""
    from datetime import UTC, datetime, timedelta

    week_ago = datetime.now(UTC) - timedelta(days=7)
    rows = (
        await db.execute(
            select(Application).where(
                Application.user_id == user_id,
                Application.created_at >= week_ago,
            )
        )
    ).scalars().all()
    return {
        "week": {
            "new_applications": len(rows),
            "applied": sum(1 for r in rows if r.applied_at is not None),
            "approved": sum(1 for r in rows if r.status == "APPROVED"),
            "prepared": sum(1 for r in rows if r.status == "PREPARED"),
        }
    }
