"""Job discovery pipeline tests (Sprint 3, doc sections 9-11, 46)."""

from app.adapters.base import RawJob
from app.adapters.mock import MOCK_JOBS, MockSource
from app.intelligence.extraction.normalize import (
    extract_skills,
    normalize_location,
    normalize_salary,
    normalize_title,
    parse_salary_lpa,
)


def test_normalize_location_aliases():
    assert normalize_location("Gurugram, Haryana, India") == "gurgaon"
    assert normalize_location("Gurgaon") == "gurgaon"
    assert normalize_location("Bengaluru, India") == "bangalore"
    assert normalize_location("New Delhi, India") == "delhi"
    assert normalize_location("Remote - Global") == "remote"
    assert normalize_location(None) is None


def test_normalize_title():
    assert normalize_title("Sr. AI/ML Engineer II") == "AI/ML Engineer"
    assert normalize_title("Generative AI Engineer") in ("GenAI Engineer", "AI Engineer")
    assert normalize_title("Machine Learning Engineer") == "ML Engineer"
    assert normalize_title("Senior Data Scientist") == "Data Scientist"


def test_parse_salary_lpa():
    assert parse_salary_lpa("15-20 LPA") == (15.0, 20.0)
    assert parse_salary_lpa("1500000-2500000") == (15.0, 25.0)
    assert parse_salary_lpa("18 lakhs") == (18.0, 18.0)


def test_extract_skills():
    skills = extract_skills("Must have Python, RAG and LangGraph experience. AWS preferred.")
    assert "python" in skills
    assert "rag" in skills
    assert "langgraph" in skills
    assert "aws" in skills
    assert "kubernetes" not in skills


def test_normalize_salary_inr_annual():
    raw = RawJob(source="mock", company="X", title="AI Engineer",
                 salary_min=1500000, salary_max=2500000, salary_currency="INR")
    lo, hi, cur = normalize_salary(raw)
    assert (lo, hi, cur) == (15.0, 25.0, "INR")


def test_mock_jobs_valid():
    """Adapter contract: every fixture job validates."""
    assert all(j.validate() for j in MOCK_JOBS)
    assert len(MOCK_JOBS) >= 5


async def test_mock_source_fetch():
    source = MockSource()
    jobs = await source.fetch_company("all")
    assert len(jobs) == len(MOCK_JOBS)
    assert all(j.source.startswith("mock") for j in jobs)


def test_raw_job_validation():
    assert RawJob(source="x", company="Y", title="AI Engineer").validate()
    assert not RawJob(source="x", company="Y", title="").validate()
    assert not RawJob(source="x", company="", title="AI Engineer").validate()
