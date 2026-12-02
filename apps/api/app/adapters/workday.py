"""Workday public CXS (candidate experience service) JSON endpoint adapter.

Endpoint: https://{tenant}.wd{n}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs
Public, documented JSON API used by most large MNCs — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob, _strip_html
from app.core.models import ModelRouter


class WorkdaySource(JobSourceAdapter):
    name = "workday"

    async def detect(self, board_id: str) -> bool:
        """board_id format: 'tenant/site' e.g. 'americanexpress/global'."""
        try:
            tenant, site = board_id.split("/", 1)
        except ValueError:
            return False
        # probe common workday host patterns
        for host in (f"{tenant}.wd1.myworkdayjobs.com", f"{tenant}.wd3.myworkdayjobs.com",
                     f"{tenant}.wd5.myworkdayjobs.com", f"{tenant}.wd103.myworkdayjobs.com"):
            url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
            try:
                async with httpx.AsyncClient(timeout=10.0, verify=ModelRouter.SYSTEM_CA) as client:
                    resp = await client.post(url, json={"appliedFacets": {}, "limit": 1, "offset": 0})
                if resp.status_code == 200 and resp.json().get("total"):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        tenant, site = board_id.split("/", 1)
        for host in (f"{tenant}.wd1.myworkdayjobs.com", f"{tenant}.wd3.myworkdayjobs.com",
                     f"{tenant}.wd5.myworkdayjobs.com", f"{tenant}.wd103.myworkdayjobs.com"):
            base = f"https://{host}/wday/cxs/{tenant}/{site}"
            try:
                async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA) as client:
                    # fetch first 20 pages of 20 (400 jobs max per run)
                    total_jobs: list[dict] = []
                    for offset in range(0, 400, 20):
                        resp = await client.post(
                            f"{base}/jobs",
                            json={"appliedFacets": {}, "limit": 20, "offset": offset},
                        )
                        if resp.status_code != 200:
                            break
                        data = resp.json()
                        batch = data.get("jobPostings", [])
                        total_jobs.extend(batch)
                        if len(batch) < 20 or offset + 20 >= data.get("total", 0):
                            break
            except Exception:  # noqa: BLE001
                continue

            jobs: list[RawJob] = []
            for j in total_jobs:
                title = j.get("title", "")
                location = j.get("locationsText") or (j.get("location") or {}).get("descriptor") if isinstance(j.get("location"), dict) else j.get("locationsText")
                posted = j.get("postedOn")  # e.g. "Posted Today", "Posted 3 Days Ago"
                jobs.append(
                    RawJob(
                        source="workday",
                        company=tenant.replace("myworkday", "").title(),
                        title=title,
                        location=location,
                        is_remote="remote" in (location or "").lower(),
                        description=_strip_html(j.get("jobPostingInfo", {}).get("jobDescription")) if isinstance(j.get("jobPostingInfo"), dict) else None,
                        application_url=f"https://{host}/en-US/{site}/job/{j.get('bulletFields', [''])[-1]}/{j.get('title', '').replace(' ', '-')}" if j.get("bulletFields") else None,
                        posted_at=None,  # relative strings normalized later
                        source_job_id=j.get("jobPostingId"),
                        salary_raw=(j.get("jobPostingInfo", {}) or {}).get("jobRequisitionLocation", {}).get("descriptor") if isinstance(j.get("jobPostingInfo"), dict) else None,
                    )
                )
            if jobs:
                return [j for j in jobs if j.validate()]
        return []
