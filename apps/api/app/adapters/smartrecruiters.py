"""SmartRecruiters public API adapter.

Endpoint: https://api.smartrecruiters.com/v1/companies/{company}/postings
Public, documented, no auth — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob, dt_fromisoformat
from app.core.models import ModelRouter

SR_BASE = "https://api.smartrecruiters.com/v1/companies"


class SmartRecruitersSource(JobSourceAdapter):
    name = "smartrecruiters"

    async def detect(self, board_id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=ModelRouter.SYSTEM_CA) as client:
                resp = await client.get(f"{SR_BASE}/{board_id}/postings", params={"limit": 1})
            if resp.status_code != 200:
                return False
            data = resp.json()
            return (data.get("totalFound") or 0) > 0
        except Exception:  # noqa: BLE001
            return False

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        jobs: list[RawJob] = []
        async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA) as client:
            # first page to learn total
            resp = await client.get(f"{SR_BASE}/{board_id}/postings", params={"limit": 50, "offset": 0})
            resp.raise_for_status()
            data = resp.json()
            postings = data.get("content", [])
            total = data.get("totalFound", 0)

            all_postings = list(postings)
            for offset in range(50, min(total, 400), 50):
                page = await client.get(f"{SR_BASE}/{board_id}/postings", params={"limit": 50, "offset": offset})
                if page.status_code != 200:
                    break
                batch = page.json().get("content", [])
                all_postings.extend(batch)
                if len(batch) < 50:
                    break

        for j in all_postings:
            if j.get("visibility") not in (None, "INTERNAL"):
                continue
            loc = j.get("location") or {}
            city = loc.get("city")
            region = loc.get("region")
            country = (loc.get("country") or "").upper()
            parts = [p for p in (city, region, country) if p]
            location = ", ".join(parts) or None
            is_remote = bool(loc.get("remote")) or "remote" in (location or "").lower()
            exp = j.get("experienceLevel")
            exp_label = exp.get("label") if isinstance(exp, dict) else exp

            company_name = (j.get("company") or {}).get("name") or board_id
            released = j.get("releasedDate")

            jobs.append(
                RawJob(
                    source="smartrecruiters",
                    company=company_name,
                    title=j.get("name", ""),
                    location=location,
                    is_remote=is_remote,
                    employment=(j.get("typeOfEmployment") or {}).get("label", "").lower() or None,
                    experience_required=exp_label,
                    application_url=f"https://jobs.smartrecruiters.com/{board_id}/{j.get('uuid')}" if j.get("uuid") else None,
                    posted_at=dt_fromisoformat(released) if released else None,
                    source_job_id=j.get("id"),
                )
            )
        return [j for j in jobs if j.validate()]
