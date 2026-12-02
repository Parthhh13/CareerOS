"""Job normalization (doc section 10): RawJob -> canonical fields."""
import re
from datetime import UTC, datetime, timedelta

# Location normalization: alias -> canonical
LOCATION_ALIASES = {
    "gurugram": "gurgaon",
    "gurgaon": "gurgaon",
    "new delhi": "delhi",
    "delhi": "delhi",
    "delhi ncr": "delhi ncr",
    "ncr": "delhi ncr",
    "noida": "noida",
    "greater noida": "noida",
    "bangalore": "bangalore",
    "bengaluru": "bangalore",
    "hyderabad": "hyderabad",
    "pune": "pune",
    "mumbai": "mumbai",
    "chennai": "chennai",
    "india": "india",
    "remote": "remote",
}

# Title normalization: patterns -> canonical role
TITLE_PATTERNS = [
    (r"\bai\s*/?\s*ml\s+engineer\b", "AI/ML Engineer"),
    (r"\bml\s+engineer\b", "ML Engineer"),
    (r"\bmachine\s+learning\s+engineer\b", "ML Engineer"),
    (r"\bai\s+engineer\b", "AI Engineer"),
    (r"\bgenai\s+engineer\b", "GenAI Engineer"),
    (r"\bgenerative\s+ai\s+engineer\b", "GenAI Engineer"),
    (r"\bllm\s+engineer\b", "LLM Engineer"),
    (r"\bagentic\s+ai\s+engineer\b", "Agentic AI Engineer"),
    (r"\bapplied\s+ai\s+engineer\b", "Applied AI Engineer"),
    (r"\bdata\s+scientist\b", "Data Scientist"),
    (r"\bdata\s+engineer\b", "Data Engineer"),
    (r"\bsoftware\s+engineer\b", "Software Engineer"),
    (r"\bnlp\s+engineer\b", "NLP Engineer"),
]


def normalize_location(raw: str | None) -> str | None:
    """'Gurugram, Haryana, India' -> 'gurgaon'; 'Remote' -> 'remote'."""
    if not raw:
        return None
    low = raw.lower()
    if "remote" in low:
        return "remote"
    for alias, canonical in LOCATION_ALIASES.items():
        if alias in low:
            return canonical
    # fallback: first comma-separated part
    return (re.split(r"[,–-]", low)[0].strip() or None)[:100]


def normalize_title(raw: str) -> str:
    """'Sr. AI/ML Engineer II' -> 'AI/ML Engineer'."""
    low = raw.lower().strip()
    for pattern, canonical in TITLE_PATTERNS:
        if re.search(pattern, low):
            return canonical
    # fallback: strip seniority noise
    cleaned = re.sub(r"\b(sr\.?|senior|jr\.?|junior|ii|iii|iv|lead|principal|staff)\b", "", low)
    return (re.sub(r"\s+", " ", cleaned).strip() or low)[:200]


def normalize_company(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.lower().strip())


def _parse_lpa_number(token: str) -> float | None:
    """'15' / '15.5' -> 15.0 (LPA); '1500000' -> 150.0 LPA."""
    try:
        val = float(token)
    except ValueError:
        return None
    if val > 100000:  # raw annual INR
        return round(val / 100000, 1)
    return val


def parse_salary_lpa(text: str | None) -> tuple[float | None, float | None]:
    """'15-20 LPA' / '15,00,000-25,00,000' / '15 to 20' -> (min, max) in LPA."""
    if not text:
        return None, None
    low = text.lower().replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|l\b)?", low)
    if match:
        lo, hi = _parse_lpa_number(match.group(1)), _parse_lpa_number(match.group(2))
        if lo is not None and hi is not None:
            return lo, hi
    single = re.search(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?)", low)
    if single:
        val = _parse_lpa_number(single.group(1))
        return val, val
    return None, None


def normalize_salary(raw_job) -> tuple[float | None, float | None, str | None]:
    """Returns (salary_min_lpa, salary_max_lpa, currency).

    Native currency annual values are converted: USD annual -> LPA equivalent
    is NOT attempted (wrong to guess FX); INR annual -> LPA directly.
    """
    currency = (raw_job.salary_currency or "").upper() or None

    if raw_job.salary_min is not None and currency == "INR":
        lo = round(raw_job.salary_min / 100000, 1)
        hi = round((raw_job.salary_max or raw_job.salary_min) / 100000, 1)
        return lo, hi, currency

    # salary given as text (e.g. "15-20 LPA")
    lo, hi = parse_salary_lpa(raw_job.salary_raw or raw_job.description or "")
    if lo is not None:
        return lo, hi, currency or "INR"

    # Non-INR salaries: keep raw annual values, flag currency (no FX guessing)
    if raw_job.salary_min is not None:
        return raw_job.salary_min, raw_job.salary_max, currency
    return None, None, currency


def parse_relative_posted(text: str | None) -> datetime | None:
    """Workday-style 'Posted 3 Days Ago' / 'Posted Today' -> datetime."""
    if not text:
        return None
    low = text.lower()
    now = datetime.now(UTC)
    if "today" in low:
        return now
    match = re.search(r"(\d+)\s*day", low)
    if match:
        return now - timedelta(days=int(match.group(1)))
    match = re.search(r"(\d+)\s*month", low)
    if match:
        return now - timedelta(days=int(match.group(1)) * 30)
    return None


SKILL_KEYWORDS = [
    "python", "sql", "rag", "langgraph", "langchain", "llm", "genai", "pytorch",
    "tensorflow", "transformers", "fastapi", "django", "docker", "kubernetes",
    "aws", "azure", "gcp", "cuda", "nlp", "computer vision", "fine-tuning",
    "vector", "embeddings", "mlops", "spark", "databricks", "java", "scala",
    "react", "agentic", "n8n", "vllm", "machine learning", "deep learning",
]


def extract_skills(text: str | None) -> list[str]:
    if not text:
        return []
    low = text.lower()
    return [kw for kw in SKILL_KEYWORDS if kw in low]


# ---------------------------------------------------------------------------
# AI relevance gate — a job is "AI-relevant" only if title or description
# hits enough AI signals (user: "I want AI tech jobs only")
# ---------------------------------------------------------------------------

TITLE_AI_SIGNALS = [
    "ai", "ml", "machine learning", "deep learning", "llm", "genai",
    "generative", "data scientist", "nlp", "computer vision", "agentic",
    "mlops", "prompt", "chatbot", "intelligent automation",
]

DESC_AI_SIGNALS = [
    "machine learning", "deep learning", " llm", "llms", "genai", "generative ai",
    "rag", "retrieval", "nlp", "natural language", "computer vision", "pytorch",
    "tensorflow", "neural network", "ai/ml", "ml models", "ai models",
    "prompt engineering", "langchain", "langgraph", "agentic", "chatbot",
    "mlops", "model training", "artificial intelligence", "data science",
]


def is_ai_relevant(title: str, description: str | None) -> bool:
    """JD-level relevance: title must hit an AI signal, AND description must
    confirm real AI work (>=2 signals) OR title is strongly AI-specific."""
    low_title = (title or "").lower()
    low_desc = (description or "").lower()

    title_hits = [s for s in TITLE_AI_SIGNALS if s in low_title]
    if not title_hits:
        return False

    # Strong titles (the job IS an AI job) pass on title alone
    strong = ("ai engineer", "ml engineer", "machine learning engineer", "ai/ml",
              "data scientist", "genai", "generative ai", "llm", "nlp engineer",
              "computer vision", "mlops", "agentic")
    if any(s in low_title for s in strong):
        return True

    # Weak title hits ("software engineer - AI team") need JD confirmation
    desc_hits = sum(1 for s in DESC_AI_SIGNALS if s in low_desc)
    return desc_hits >= 2


# ---------------------------------------------------------------------------
# Experience requirement parsing + applicability (user: can apply to 0-3 YOE;
# hide 5+/4+ minimum requirements)
# ---------------------------------------------------------------------------

MAX_APPLICABLE_YOE = 3  # user's ceiling for "can apply"


def parse_experience_requirement(text: str | None) -> float | None:
    """'5+ years' / '2-4 years' / '3 to 5 yrs' -> minimum years (5.0, 2.0, 3.0)."""
    if not text:
        return None
    low = text.lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*(?:year|yr)", low)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:year|yr)", low)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def extract_experience_requirement(job_text: str | None) -> float | None:
    """Scan title/description for experience requirements."""
    if not job_text:
        return None
    low = job_text.lower()
    # prefer explicit "years of experience" phrasing
    for m in re.finditer(
        r"(\d+(?:\.\d+)?)\s*(?:\+|-|to|–)?\s*(?:\d+(?:\.\d+)?)?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp\b)",
        low,
    ):
        try:
            return float(m.group(1))
        except ValueError:
            continue
    return parse_experience_requirement(job_text)


def is_applicable_experience(yoe_required: float | None) -> bool:
    """User can apply to 0-3 YOE requirements; 5+ minimums are not applicable.

    None (not stated) -> applicable, shown for manual review.
    """
    if yoe_required is None:
        return True
    return yoe_required <= MAX_APPLICABLE_YOE
