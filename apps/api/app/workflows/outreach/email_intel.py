"""Email intelligence (doc section 32) — classifier + thread matching.

Classifies application-related emails into structured categories and updates
application status. Runtime-authorized Gmail integration lands later; this
service works on any email payload (manual entry / connector / IMAP).
"""
from datetime import UTC, datetime

from app.core.logging import get_logger
from app.database.models.applications import Application
from app.database.models.outreach import Outreach
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

CATEGORIES = [
    "APPLICATION_CONFIRMATION", "INTERVIEW", "ASSESSMENT", "RECRUITER_OUTREACH",
    "REJECTION", "OFFER", "FOLLOW_UP_REQUIRED", "OTHER",
]

# keyword rules per category (lexical classifier; LLM refinement optional)
RULES = [
    ("INTERVIEW", ["interview", "invite you to interview", "interview invitation", "schedule a call",
                   "discussion about your application", "call with our team", "panel"]),
    ("OFFER", ["offer", "compensation package", "pleasure to extend", "joining bonus", "congratulations! offer"]),
    ("ASSESSMENT", ["assessment", "coding challenge", "take-home", "hackerrank", "test link",
                    "assignment attached", "complete the test"]),
    ("REJECTION", ["unfortunately", "regret to inform", "decided not to move forward", "position has been filled",
                   "will not be progressing", "unable to proceed"]),
    ("APPLICATION_CONFIRMATION", ["received your application", "thank you for applying", "application has been",
                                  "we've received", "application confirmed"]),
    ("RECRUITER_OUTREACH", ["came across your profile", "opportunity at", "would you be interested in",
                            "saw your resume", "exciting opportunity"]),
    ("FOLLOW_UP_REQUIRED", ["please provide", "can you share", "documents required", "send us"]),
]


def classify_email(subject: str, body: str) -> dict:
    """Classify one email into a category + confidence."""
    text = f"{subject}\n{body}".lower()
    scores = {}
    for category, keywords in RULES:
        hits = sum(1 for k in keywords if k in text)
        if hits:
            # subject hits weigh double
            subj_hits = sum(1 for k in keywords if k in subject.lower())
            scores[category] = hits + subj_hits
    if not scores:
        return {"category": "OTHER", "confidence": 40}
    best = max(scores, key=scores.get)
    confidence = min(95, 55 + scores[best] * 12)
    return {"category": best, "confidence": confidence}


def match_application(subject: str, body: str, company: str | None, applications: list[Application]) -> Application | None:
    """Match an email to an application by company name in the thread."""
    if company:
        for a in applications:
            if a.company_name.lower() in company.lower() or company.lower() in a.company_name.lower():
                return a
    text = f"{subject} {body}".lower()
    for a in applications:
        if a.company_name.lower() in text:
            return a
    return None


# status transitions per category (doc section 32)
STATUS_MAP = {
    "APPLICATION_CONFIRMATION": None,  # stays APPLIED
    "INTERVIEW": "INTERVIEW",
    "ASSESSMENT": "SCREENING",
    "REJECTION": "REJECTED",
    "OFFER": "OFFER",
}


async def process_email(
    user_id: int,
    subject: str,
    body: str,
    company: str | None,
    db: AsyncSession,
) -> dict:
    """Process one email: classify, match to application, update status + outreach."""
    classification = classify_email(subject, body)
    category = classification["category"]

    apps = (
        await db.execute(select(Application).where(Application.user_id == user_id))
    ).scalars().all()
    matched = match_application(subject, body, company, apps)

    result = {
        "category": category,
        "confidence": classification["confidence"],
        "matched_application": None,
        "status_updated": None,
    }

    if matched is None:
        return result

    result["matched_application"] = matched.id

    # update application status per category
    new_status = STATUS_MAP.get(category)
    if new_status and matched.status not in ("REJECTED", "ACCEPTED", "CLOSED"):
        matched.status = new_status
        result["status_updated"] = new_status

        # interview: prepare follow-up task
        if category == "INTERVIEW":
            log.info("interview_detected", application_id=matched.id)

    # recruiter reply to an outreach thread
    if category in ("INTERVIEW", "ASSESSMENT", "RECRUITER_OUTREACH"):
        outreach = (
            await db.execute(
                select(Outreach).where(
                    Outreach.user_id == user_id,
                    Outreach.application_id == matched.id,
                    Outreach.status == "SENT",
                )
            )
        ).scalars().first()
        if outreach:
            outreach.status = "REPLIED"
            outreach.replied_at = datetime.now(UTC)
            result["outreach_replied"] = outreach.id

    await db.commit()
    return result
