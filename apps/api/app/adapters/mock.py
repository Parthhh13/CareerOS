"""Mock job source — realistic AI jobs fixture for development and tests (doc section 59).

Also the contract reference: every real adapter must produce RawJobs that
canonicalize identically to these.
"""
import datetime as dt

from app.adapters.base import JobSourceAdapter, RawJob


def _days_ago(n: int) -> dt.datetime:
    return dt.datetime.now(dt.UTC) - dt.timedelta(days=n)


MOCK_JOBS = [
    RawJob(
        source="mock", company="American Express", title="AI Engineer",
        location="Gurugram, India", employment="full_time",
        description=("Production LLM systems role. Must-have: Python, LLMs, RAG, backend engineering, "
                     "deployment. Preferred: AWS, Kubernetes. Build and scale AI systems for card "
                     "member experiences. 2-4 years experience."),
        skills=["Python", "LLMs", "RAG"], application_url="https://careers.americanexpress.com/jobs/ai-engineer-18472",
        salary_min=1500000, salary_max=2500000, salary_currency="INR", posted_at=_days_ago(1), source_job_id="18472",
    ),
    RawJob(
        source="mock", company="Microsoft", title="Applied AI Engineer",
        location="Bangalore, India", employment="full_time",
        description=("Applied AI engineering for Copilot experiences. Python, PyTorch, LLM evaluation, "
                     "production deployment. 3-5 years experience."),
        skills=["Python", "PyTorch", "LLMs"], application_url="https://careers.microsoft.com/jobs/applied-ai-9911",
        salary_min=2500000, salary_max=4500000, salary_currency="INR", posted_at=_days_ago(2), source_job_id="9911",
    ),
    RawJob(
        source="mock", company="Zeta", title="GenAI Engineer",
        location="Hyderabad, India", employment="full_time",
        description=("GenAI platform engineering: RAG pipelines, LangGraph orchestration, local LLM "
                     "inference, evaluation frameworks. 2+ years."),
        skills=["RAG", "LangGraph", "Python"], application_url="https://zeta.tech/careers/genai-4471",
        salary_min=1800000, salary_max=3000000, salary_currency="INR", posted_at=_days_ago(3), source_job_id="4471",
    ),
    # duplicate of the AmEx posting on a second source — dedup test fixture
    RawJob(
        source="mock2", company="American Express", title="AI Engineer",
        location="Gurgaon", employment="full_time",
        description=("Production LLM systems role. Must-have: Python, LLMs, RAG, backend engineering, "
                     "deployment. Preferred: AWS, Kubernetes."),
        skills=["Python", "LLMs"], application_url="https://careers.americanexpress.com/jobs/ai-engineer-18472",
        posted_at=_days_ago(1), source_job_id="gh_18472",
    ),
    RawJob(
        source="mock", company="Deloitte", title="Data Engineer",
        location="Gurgaon, India", employment="full_time",
        description=("Data engineering with Spark, Databricks, Scala. ETL pipelines, lakehouse. 3+ years."),
        skills=["Spark", "Databricks", "Scala"], application_url="https://deloitte.com/careers/data-eng-772",
        posted_at=_days_ago(10), source_job_id="772",
    ),
    RawJob(
        source="mock", company="Razorpay", title="ML Engineer",
        location="Remote India", is_remote=True, employment="full_time",
        description="ML models for risk and payments. Python, SQL, feature engineering.",
        skills=["Python", "SQL"], application_url="https://razorpay.com/jobs/ml-331",
        posted_at=_days_ago(45), source_job_id="331",
    ),
]


class MockSource(JobSourceAdapter):
    name = "mock"

    async def detect(self, board_id: str) -> bool:
        return board_id == "mock"

    async def fetch_company(self, board_id: str) -> list[RawJob]:
        return [j for j in MOCK_JOBS if board_id in ("mock", "all")]
