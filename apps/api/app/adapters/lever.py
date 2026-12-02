"""Lever public postings API adapter.

Endpoint: https://api.lever.co/v0/postings/{company}?mode=json
Public, documented, no auth — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob, _strip_html, dt_fromisoformat
from app.core.models import ModelRouter

LEVER_BASE = "https://api.lever.co/v0/postings"


class LeverSource(JobSourceAdapter):
    name = "lever"

    async def detect(self, board_id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=ModelRouter.SYSTEM_CA) as client:
                resp = await client.get(f"{LEVER_BASE}/{board_id}", params={"mode": "json"})
            if resp.status_code != 200:
                return False
            data = resp.json()
            return isinstance(data, list) and len(data) > 0
        except Exception:  # noqa: BLE001
            return False

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA) as client:
            resp = await client.get(f"{LEVER_BASE}/{board_id}", params={"mode": "json"})
        resp.raise_for_status()
        data = resp.json()

        jobs: list[RawJob] = []
        for j in data:
            cats = j.get("categories") or {}
            description = _strip_html(j.get("descriptionBodyPlain") or j.get("descriptionPlain") or j.get("description"))
            location = cats.get("location") or j.get("country")
            created = j.get("createdAt")
            # Lever createdAt may be epoch millis (int) or ISO string
            posted = None
            if isinstance(created, (int, float)):
                from datetime import UTC, datetime

                posted = datetime.fromtimestamp(created / 1000, tz=UTC)
            elif isinstance(created, str):
                posted = dt_fromisoformat(created)
            jobs.append(
                RawJob(
                    source="lever",
                    company=board_id,
                    title=j.get("text", ""),
                    location=str(location) if location else None,
                    is_remote="remote" in (location or "").lower(),
                    employment=(cats.get("commitment") or "").lower() or None,
                    description=description,
                    skills=(cats.get("skills") or []),
                    application_url=j.get("applyUrl") or j.get("hostedUrl"),
                    posted_at=posted,
                    source_job_id=j.get("id"),
                )
            )
        return [j for j in jobs if j.validate()]
