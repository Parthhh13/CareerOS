"""Learning system tests (Sprint 11, doc sections 34, 35)."""
from app.workflows.learning.metrics import strategy_recommendations


def test_role_priority_recommendation():
    metrics = {
        "overview": {"applied": 10, "rejection_rate": 30},
        "role_performance": [
            {"role": "GenAI Engineer", "applied": 5, "rate": 20.0},
            {"role": "Data Scientist", "applied": 4, "rate": 0.0},
        ],
        "resume_performance": {},
    }
    recs = strategy_recommendations(metrics)
    types = [r["type"] for r in recs]
    assert "role_priority" in types
    assert any("GenAI Engineer" in str(r) for r in recs)


def test_role_depriority_recommendation():
    metrics = {
        "overview": {"applied": 10, "rejection_rate": 30},
        "role_performance": [
            {"role": "Data Scientist", "applied": 4, "rate": 2.5},
        ],
        "resume_performance": {},
    }
    recs = strategy_recommendations(metrics)
    assert any(r["type"] == "role_depriority" for r in recs)


def test_resume_version_recommendation():
    metrics = {
        "overview": {"applied": 10, "rejection_rate": 20},
        "role_performance": [],
        "resume_performance": {
            "tailored": {"count": 6, "interview_rate": 16.7},
            "untailored": {"count": 4, "interview_rate": 0.0},
        },
    }
    recs = strategy_recommendations(metrics)
    assert any(r["type"] == "resume_version" for r in recs)


def test_high_rejection_threshold_recommendation():
    metrics = {
        "overview": {"applied": 12, "rejection_rate": 58.3},
        "role_performance": [],
        "resume_performance": {},
    }
    recs = strategy_recommendations(metrics)
    assert any(r["type"] == "fit_threshold" for r in recs)


def test_insufficient_data():
    recs = strategy_recommendations({"overview": {}, "role_performance": [], "resume_performance": {}})
    assert any(r["type"] == "insufficient_data" for r in recs)


def test_no_automatic_changes():
    """Recommendations are proposals only — never direct mutations (doc section 34)."""
    metrics = {
        "overview": {"applied": 10, "rejection_rate": 60},
        "role_performance": [{"role": "X", "applied": 5, "rate": 25.0}],
        "resume_performance": {},
    }
    recs = strategy_recommendations(metrics)
    assert all(isinstance(r, dict) and "recommendation" in r for r in recs)
    # every recommendation is advisory text, not a mutation
    assert all(r["type"] != "mutation" for r in recs)
