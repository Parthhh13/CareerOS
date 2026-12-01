"""Resume import pipeline (Sprint 2) — parse PDF, extract structured drafts via LLM.

Drafts are returned unreviewed; nothing enters the Evidence Bank until the user
commits them in the Profile UI (evidence-grounding principle, doc section 7).
"""
import datetime as dt
from pathlib import Path

import pdfplumber
from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter

log = get_logger(__name__)

EXTRACTION_PROMPT = """You are a resume parser. Extract structured data from the resume text below.
Return ONLY valid JSON with this exact shape (empty lists if not found, never invent anything):
{
  "candidate": {"name": str, "current_role": str | null, "summary": str | null},
  "experience": [{"employer": str, "title": str, "location": str | null, "start_date": str | null, "end_date": str | null, "is_current": bool, "summary": str | null}],
  "projects": [{"name": str, "description": str, "role": str | null, "technologies": [str]}],
  "skills": [{"name": str, "category": str | null, "proficiency": str | null}],
  "certifications": [{"name": str, "issuer": str | null, "issue_date": str | null}],
  "education": [{"institution": str, "degree": str, "field": str | null, "start_year": str | null, "end_year": str | null}]
}

Rules:
- Use ONLY facts present in the resume text.
- Dates: keep as written in the resume (e.g. "2023", "Jan 2024").
- is_current: true only if the resume marks the role as present/current.
- proficiency: only if the resume implies it; otherwise null.

RESUME TEXT:
"""


def extract_pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


async def parse_resume(path: Path) -> dict:
    """Parse a resume file into structured draft data via the LLM."""
    text = extract_pdf_text(path)
    if not text.strip():
        raise ValueError("No extractable text in resume PDF")
    client = LLMClient(ModelRouter().chat_config)
    raw = await client.chat(
        [{"role": "user", "content": EXTRACTION_PROMPT + text}],
        temperature=0.0,
    )
    return _parse_json(raw)


def _parse_json(raw: str) -> dict:
    """Robustly extract the JSON object from an LLM response."""
    import json
    import re

    # strip markdown fences if present
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError("LLM did not return valid JSON") from None


def save_master_resume(path: Path, storage_dir: Path, user_id: int) -> Path:
    """Store the uploaded resume as the immutable Master Resume (doc section 16)."""
    dest_dir = storage_dir / f"user_{user_id}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d")
    dest = dest_dir / f"master_resume_{stamp}{path.suffix.lower()}"
    dest.write_bytes(path.read_bytes())
    return dest
