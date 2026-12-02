"""Greenhouse public board API adapter.

Endpoint: https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true
Public, documented, no auth — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob, _strip_html, dt_fromisoformat
from app.core.models import ModelRouter

GREENHOUSE_BASE = "https://boards-api.greenhouse.io/v1/boards"


class GreenhouseSource(JobSourceAdapter):
    name = "greenhouse"

    async def detect(self, board_id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=ModelRouter.SYSTEM_CA) as client:
                resp = await client.get(f"{GREENHOUSE_BASE}/{board_id}/jobs")
            return resp.status_code == 200
        except Exception:  # noqa: BLE001
            return False

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA) as client:
            resp = await client.get(f"{GREENHOUSE_BASE}/{board_id}/jobs", params={"content": "true"})
        resp.raise_for_status()
        data = resp.json()

        jobs: list[RawJob] = []
        for j in data.get("jobs", []):
            content = _strip_html(j.get("content"))
            jobs.append(
                RawJob(
                    source="greenhouse",
                    company=j.get("company_name") or board_id,
                    title=j.get("title", ""),
                    location=(j.get("location") or {}).get("name"),
                    is_remote=bool((j.get("location") or {}).get("name", "").lower().find("remote") >= 0),
                    description=content,
                    application_url=j.get("absolute_url"),
                    posted_at=dt_fromisoformat(j.get("first_published") or j.get("updated_at")),
                    source_job_id=str(j.get("id")),
                )
            )
        return [j for j in jobs if j.validate()]
