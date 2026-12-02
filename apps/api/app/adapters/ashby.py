"""Ashby public job board API adapter.

Endpoint: https://api.ashbyhq.com/posting-api/job-board/{company}?includeCompensation=true
Public, documented, no auth — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob, _strip_html, dt_fromisoformat
from app.core.models import ModelRouter

ASHBY_BASE = "https://api.ashbyhq.com/posting-api/job-board"


class AshbySource(JobSourceAdapter):
    name = "ashby"

    async def detect(self, board_id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=ModelRouter.SYSTEM_CA) as client:
                resp = await client.get(f"{ASHBY_BASE}/{board_id}")
            if resp.status_code != 200:
                return False
            data = resp.json()
            jobs = data.get("jobs")
            return isinstance(jobs, list) and bool(jobs)
        except Exception:  # noqa: BLE001
            return False

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA) as client:
            resp = await client.get(f"{ASHBY_BASE}/{board_id}", params={"includeCompensation": "true"})
        resp.raise_for_status()
        data = resp.json()

        jobs: list[RawJob] = []
        for j in data.get("jobs") or []:
            if not isinstance(j, dict) or not j.get("isListed", True):
                continue
            comp_obj = j.get("compensation") or {}
            salary_min = salary_max = None
            currency = None
            for component in comp_obj.get("summaryComponents") or []:
                if component.get("compensationType") == "Salary":
                    salary_min = component.get("minValue")
                    salary_max = component.get("maxValue")
                    currency = component.get("currencyCode")
                    break
            description = _strip_html(j.get("descriptionPlain") or j.get("descriptionHtml"))
            location = j.get("location")
            jobs.append(
                RawJob(
                    source="ashby",
                    company=board_id,
                    title=j.get("title", ""),
                    location=location,
                    is_remote=bool(j.get("isRemote")),
                    salary_min=salary_min,
                    salary_max=salary_max,
                    salary_currency=currency,
                    employment=(j.get("employmentType") or "").lower() or None,
                    description=description,
                    application_url=j.get("applyUrl") or j.get("jobUrl"),
                    posted_at=dt_fromisoformat(j.get("publishedAt")) if j.get("publishedAt") else None,
                    source_job_id=j.get("id"),
                )
            )
        return [j for j in jobs if j.validate()]
