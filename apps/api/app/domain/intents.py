"""Chat intent system (doc sections 24, 42, 43).

Maps natural language to structured intents, extracts entities, resolves
context ("that one"), and executes via tools/background runs.
"""
import re

from app.core.logging import get_logger

log = get_logger(__name__)

INTENTS = [
    "SEARCH_JOBS", "FILTER_JOBS", "ANALYZE_JOB", "EXPLAIN_DECISION", "SCORE_JOB",
    "ENRICH_FEED", "STRONG_MATCHES", "SHOW_APPLICATIONS", "SHOW_INTERVIEWS",
    "PREPARE_RESUME", "SHOW_ANALYTICS", "UPDATE_PREFERENCES", "UPDATE_JOB_POLICY",
    "DISCOVER_JOBS", "SHOW_FOLLOWUPS", "GREETING", "HELP", "UNKNOWN",
]


def _extract_location(text: str) -> str | None:
    """Known location mentions."""
    low = text.lower()
    known = ["gurgaon", "gurugram", "delhi", "noida", "bangalore", "bengaluru",
             "hyderabad", "pune", "mumbai", "chennai", "remote", "india"]
    for k in known:
        if k in low:
            return "bangalore" if k == "bengaluru" else k
    return None


def _extract_number(text: str, pattern: str) -> float | None:
    match = re.search(pattern, text.lower())
    if match:
        try:
            return float(match.group(1))
        except (ValueError, IndexError):
            return None
    return None


def extract_intent(message: str) -> dict:
    """Map a natural-language message to a structured intent + entities (doc section 42)."""
    low = message.lower().strip()

    # greeting
    if low in ("hi", "hello", "hey", "good morning", "good evening") or low.startswith("good morning"):
        return {"intent": "GREETING", "entities": {}}

    # help
    if "help" in low or "what can you do" in low:
        return {"intent": "HELP", "entities": {}}

    # discover jobs (fetch from sources)
    if re.search(r"\b(discover|scan|fetch)\b.*\bjobs?\b|\brun\b.*\bdiscover", low):
        return {"intent": "DISCOVER_JOBS", "entities": {}}

    # strong/good matches
    if re.search(r"strong (match|opportunit)|good match|best match|top (match|job|opportunit)", low):
        return {"intent": "STRONG_MATCHES", "entities": {}}

    # fit threshold filter: "80+", "above 85", "at least 80% fit"
    fit_threshold = None
    if re.search(r"\d{2}\s*(?:\+%|\+\s*fit|%\s*fit|fit)", low) or re.search(r"(?:above|at least|over)\s*\d{2}\s*(?:fit|%|$)", low):
        fit_threshold = _extract_number(low, r"(\d{2})\s*(?:\+%|\+\s*fit|%\s*fit|fit)")

    # enrich/analyze feed: "analyze the top 10", "score all jobs", "analyze new jobs"
    if re.search(r"\b(analy[sz]e|score|rank)\b", low) and "why" not in low and re.search(r"\b(job|jobs|feed|them|all|new|top|application)\b", low):
        limit_match = _extract_number(low, r"top\s*(\d+)")
        return {
            "intent": "ENRICH_FEED",
            "entities": {"limit": int(limit_match) if limit_match else 20},
        }

    # explain decision: "why is X 94", "why did you reject", "explain"
    if re.search(r"\bwhy\b|\bexplain\b", low):
        return {"intent": "EXPLAIN_DECISION", "entities": {"fit_threshold": fit_threshold}}

    # score a specific job
    if re.search(r"\bscore\b.*\bjob\b|\bfit\b.*\bjob\b", low):
        return {"intent": "SCORE_JOB", "entities": {}}

    # search: "find AI engineer jobs in gurgaon paying 15"
    if re.search(r"\b(find|search|show|looking for|any)\b.*\b(job|jobs|role|roles|position|hiring)\b", low):
        role_match = re.search(r"\b(?:ai|ml|genai|llm|data science|data|python|backend|frontend|full stack|software)[\s-]*(?:engineer|developer|scientist|intern|analyst)?\b", low)
        return {
            "intent": "SEARCH_JOBS",
            "entities": {
                "keyword": role_match.group(0).strip() if role_match else None,
                "location": _extract_location(low),
                "posted_within_days": 2 if "48 hours" in low or "last 2 days" in low else (7 if "week" in low else None),
                "fit_threshold": fit_threshold if fit_threshold and fit_threshold >= 10 else None,
            },
        }

    # filter: "only show 80+ fit"
    if fit_threshold and re.search(r"\b(only|filter|fit)\b", low):
        return {"intent": "FILTER_JOBS", "entities": {"fit_threshold": fit_threshold}}

    # analytics
    if re.search(r"\b(analytics|interview rate|conversion|how many)\b", low):
        return {"intent": "SHOW_ANALYTICS", "entities": {}}

    # applications
    if re.search(r"\b(application|applied|tracker)\b", low):
        return {"intent": "SHOW_APPLICATIONS", "entities": {}}

    # interviews
    if re.search(r"\binterview\b", low):
        return {"intent": "SHOW_INTERVIEWS", "entities": {}}

    # resume
    if re.search(r"\b(resume|tailor|cv)\b", low):
        return {"intent": "PREPARE_RESUME", "entities": {}}

    # policy updates
    if re.search(r"\b(change|update|set)\b.*\b(policy|strategy|salary|minimum|threshold)\b", low):
        return {"intent": "UPDATE_JOB_POLICY", "entities": {}}

    # preferences
    if re.search(r"\b(stop showing|don'?t show|avoid|from now on)\b", low):
        return {"intent": "UPDATE_PREFERENCES", "entities": {}}

    return {"intent": "UNKNOWN", "entities": {}}


def resolve_context(message: str, conversation_state: dict) -> dict:
    """Resolve contextual references (doc section 43): 'that one', 'it', 'that'."""
    low = message.lower()
    entities = {}
    if re.search(r"\bthat one\b|\bthat job\b|\bit\b|\bthat\b", low):
        if conversation_state.get("last_job_id"):
            entities["job_id"] = conversation_state["last_job_id"]
    if re.search(r"\bthe (amex|first|top) one\b|\bbest one\b", low):
        if conversation_state.get("last_top_job_id"):
            entities["job_id"] = conversation_state["last_top_job_id"]
    return entities
