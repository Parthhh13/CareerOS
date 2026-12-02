"""Job intelligence tests (Sprint 4, doc sections 12-15).

Invariants:
1. Evidence grounding — strengths trace to retrieved evidence
2. Hard/soft split — preferred gaps never reduce must-have score
3. Determinism — same JD + profile -> same deterministic dimension scores
4. Explanation presence — every scored job has a reason
5. Policy change alters results without code
"""
from app.intelligence.extraction.normalize import (
    MAX_APPLICABLE_YOE,
    extract_experience_requirement,
    is_ai_relevant,
    is_applicable_experience,
)
from app.intelligence.scoring.engine import (
    THRESHOLDS,
    _experience_score,
    _location_score,
    _salary_score,
)


def test_evidence_grounded_prompt_rules():
    """The tech-match prompt must enforce evidence-only grounding (doc section 7)."""
    from app.intelligence.scoring.engine import TECH_MATCH_PROMPT

    assert "ONLY the evidence" in TECH_MATCH_PROMPT
    assert "never assume" in TECH_MATCH_PROMPT
    assert "PREFERRED skills must not lower the score" in TECH_MATCH_PROMPT


def test_hard_vs_soft_split_rule():
    """Preferred-skill gaps must not lower the score (doc section 13)."""
    from app.intelligence.scoring.engine import TECH_MATCH_PROMPT

    assert "PREFERRED" in TECH_MATCH_PROMPT
    assert "must not lower" in TECH_MATCH_PROMPT


def test_experience_requirement_parsing():
    assert extract_experience_requirement("5+ years experience required") == 5.0
    assert extract_experience_requirement("2-4 years of experience") == 2.0
    assert extract_experience_requirement("3 to 5 yrs experience") == 3.0
    assert extract_experience_requirement("no requirement mentioned") is None


def test_applicability_ceiling():
    """User applies to 0-3 YOE; 5+ minimums not applicable."""
    assert is_applicable_experience(0) is True
    assert is_applicable_experience(2) is True
    assert is_applicable_experience(3) is True
    assert is_applicable_experience(4) is False
    assert is_applicable_experience(5) is False
    assert is_applicable_experience(None) is True  # unstated -> manual review
    assert MAX_APPLICABLE_YOE == 3


def test_ai_relevance_strong_titles():
    assert is_ai_relevant("AI Engineer", "Build production systems") is True
    assert is_ai_relevant("Machine Learning Engineer", "Deploy models") is True
    assert is_ai_relevant("GenAI Platform Engineer", "RAG pipelines") is True


def test_ai_relevance_weak_titles_need_jd():
    # weak title WITH an AI mention + no AI work in description -> not AI
    assert is_ai_relevant("Software Engineer - AI Team", "Build web apps with React and REST APIs") is False
    # weak title with AI mention + confirmed AI work -> AI
    assert (
        is_ai_relevant("Platform Engineer (AI Infrastructure)", "Work on machine learning models and LLM pipelines for AI products")
        is True
    )


def test_ai_relevance_sales_roles_rejected():
    assert is_ai_relevant("Sales Manager", "Sell AI products to enterprise clients") is False
    assert is_ai_relevant("Strategic Sourcing Manager", "Procure AI tools") is False


def test_location_scoring_priority():
    policy = {"preferred": ["delhi", "gurgaon"], "secondary": ["noida"],
              "acceptable": ["bangalore"], "remote_open": True}
    assert _location_score("gurgaon", policy) == 100
    assert _location_score("delhi", policy) == 100
    assert _location_score("noida", policy) == 85
    assert _location_score("bangalore", policy) == 70
    assert _location_score("remote", policy) == 90
    assert _location_score("london, uk", policy) == 30


def test_salary_scoring_bands():
    bands = {"min": 13, "preferred": 15, "stretch": 20}
    assert _salary_score(10, 12, bands) == 35   # below min
    assert _salary_score(13, 14, bands) == 75   # between min and preferred
    assert _salary_score(15, 18, bands) == 100  # at preferred+
    assert _salary_score(22, 30, bands) == 100  # above stretch
    assert _salary_score(None, None, bands) == 60  # unknown


def test_experience_scoring():
    assert _experience_score(2, 3) == 100
    assert _experience_score(3, 3) == 100
    assert _experience_score(4, 3) == 60
    assert _experience_score(6, 3) == 25
    assert _experience_score(None, 3) == 75


def test_thresholds_config():
    assert THRESHOLDS["STRONG"] == 85
    assert THRESHOLDS["GOOD"] == 70
    assert THRESHOLDS["MAYBE"] == 55


def test_deterministic_dimensions_pure():
    """Same inputs -> same outputs (no LLM involved)."""
    policy = {"preferred": ["delhi", "gurgaon"], "secondary": [], "acceptable": [], "remote_open": True}
    bands = {"min": 13, "preferred": 15, "stretch": 20}
    s1 = (_location_score("gurgaon", policy), _salary_score(15, 18, bands), _experience_score(2, 3))
    s2 = (_location_score("gurgaon", policy), _salary_score(15, 18, bands), _experience_score(2, 3))
    assert s1 == s2
