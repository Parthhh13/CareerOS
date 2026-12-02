"""Job source adapters (doc sections 9, 22) — permitted public APIs only.

Every adapter returns RawJob objects via a common contract.
No scraping, no platform-protection bypass (doc sections 9, 55).
"""
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass
class RawJob:
    """Normalized intermediate representation before canonicalization."""

    source: str
    company: str
    title: str
    location: str | None = None
    is_remote: bool = False
    salary_raw: str | None = None
    salary_min: float | None = None  # annual, in native currency units
    salary_max: float | None = None
    salary_currency: str | None = None
    employment: str | None = None
    experience_required: str | None = None
    description: str | None = None
    skills: list[str] = field(default_factory=list)
    application_url: str | None = None
    posted_at: object | None = None  # datetime or ISO string
    applicants_count: int | None = None
    source_job_id: str | None = None

    def validate(self) -> bool:
        return bool(self.title and self.company)


def _strip_html(html: str | None) -> str | None:
    if not html:
        return None
    import html as html_mod

    text = html_mod.unescape(html)  # decode &lt; &amp; etc. first
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip() or None


def _parse_iso(ts: str | None) -> object | None:
    if not ts:
        return None
    try:
        return dt_fromisoformat(ts)
    except (ValueError, TypeError):
        return None


def dt_fromisoformat(ts: str):
    ts2 = ts.replace("Z", "+00:00")

    d = datetime.fromisoformat(ts2)
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d


class JobSourceAdapter:
    """Base class — a source adapter fetches from one ATS/board type."""

    name: str = "base"

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        raise NotImplementedError

    async def detect(self, board_id: str) -> bool:
        """Return True if this adapter can serve the given board id."""
        raise NotImplementedError


def any_remote(location: str | None, is_remote_flag: bool = False) -> bool:
    """A job is remote if flagged or the location mentions remote."""
    return is_remote_flag or "remote" in (location or "").lower()
