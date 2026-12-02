"""Workday public CXS (candidate experience service) JSON endpoint adapter.

Endpoint: https://{tenant}.wd{n}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs
Public, documented JSON API used by most large MNCs — permitted access (doc section 9).
"""
import httpx
from app.adapters.base import JobSourceAdapter, RawJob
from app.core.models import ModelRouter


class WorkdaySource(JobSourceAdapter):
    name = "workday"

    # Common Workday site names for external career sites (tenant-specific)
    SITE_SUFFIXES = ["External", "global", "NVIDIAExternalCareerSite", "job", "careers", "ExternalCareerSite"]

    def _hosts(self, tenant: str) -> list[str]:
        return [
            f"{tenant}.wd1.myworkdayjobs.com",
            f"{tenant}.wd3.myworkdayjobs.com",
            f"{tenant}.wd5.myworkdayjobs.com",
            f"{tenant}.wd10.myworkdayjobs.com",
            f"{tenant}.wd103.myworkdayjobs.com",
        ]

    def _headers(self) -> dict:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "CareerOS/0.3 (personal job discovery; contact: local user)",
        }

    async def _try_site(self, tenant: str, site: str, limit: int = 1) -> dict | None:
        """Probe one tenant/site pair. Returns JSON or None. Polite: single attempt, no hammering."""
        import asyncio as _asyncio

        for host in self._hosts(tenant):
            url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
            try:
                async with httpx.AsyncClient(timeout=12.0, verify=ModelRouter.SYSTEM_CA, headers=self._headers()) as client:
                    resp = await client.post(url, json={"appliedFacets": {}, "limit": limit, "offset": 0})
                if resp.status_code == 429:
                    await _asyncio.sleep(2)  # rate-limited: back off, try next host
                    continue
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                    except Exception:  # noqa: BLE001 — HTML error page
                        continue
                    if data.get("total"):
                        return data
                # 404/other: try next host
            except Exception:  # noqa: BLE001
                continue
        return None

    async def detect(self, board_id: str) -> bool:
        """board_id format: 'tenant/site'. Probes politely with backoff."""
        try:
            tenant, site = board_id.split("/", 1)
        except ValueError:
            return False
        return (await self._try_site(tenant, site)) is not None

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        tenant, site = board_id.split("/", 1)
        data = await self._try_site(tenant, site, limit=20)
        if data is None:
            return []
        host = self._hosts(tenant)[0]  # resolved host from probe; refine below

        # find which host actually served (retry logic: probe again cheaply)
        serving_host = None
        for h in self._hosts(tenant):
            url = f"https://{h}/wday/cxs/{tenant}/{site}/jobs"
            try:
                async with httpx.AsyncClient(timeout=12.0, verify=ModelRouter.SYSTEM_CA, headers=self._headers()) as client:
                    resp = await client.post(url, json={"appliedFacets": {}, "limit": 1, "offset": 0})
                if resp.status_code == 200:
                    serving_host = h
                    break
            except Exception:  # noqa: BLE001
                continue
        if serving_host is None:
            return []

        base = f"https://{serving_host}/wday/cxs/{tenant}/{site}"
        total_jobs: list[dict] = [data.get("jobPostings", [])]
        try:
            async with httpx.AsyncClient(timeout=30.0, verify=ModelRouter.SYSTEM_CA, headers=self._headers()) as client:
                total = data.get("total", 0)
                for offset in range(20, min(total, 400), 20):
                    resp = await client.post(
                        f"{base}/jobs",
                        json={"appliedFacets": {}, "limit": 20, "offset": offset},
                    )
                    if resp.status_code != 200:
                        break
                    batch = resp.json().get("jobPostings", [])
                    total_jobs.append(batch)
                    if len(batch) < 20:
                        break
                    await _asyncio_sleep_1()
        except Exception:  # noqa: BLE001
            pass

        jobs: list[RawJob] = []
        for batch in total_jobs:
            for j in batch:
                if not isinstance(j, dict):
                    continue
                title = j.get("title", "")
                location = j.get("locationsText")
                posted = j.get("postedOn")
                bullet = (j.get("bulletFields") or [""])[-1]
                jobs.append(
                    RawJob(
                        source="workday",
                        company=tenant.title(),
                        title=title,
                        location=location,
                        is_remote="remote" in (location or "").lower(),
                        description=None,  # enriched on detail fetch later
                        application_url=f"https://{serving_host}/en-US/{site}/job/{bullet}/{title.replace(' ', '-')}" if bullet and title else f"https://{serving_host}/en-US/{site}",
                        posted_at=posted,  # relative string normalized in canonicalize
                        source_job_id=j.get("jobPostingId"),
                    )
                )
        return [j for j in jobs if j.validate()]


async def _asyncio_sleep_1():
    import asyncio

    await asyncio.sleep(1)
