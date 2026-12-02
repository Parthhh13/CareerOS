"""Intent system tests (doc sections 42, 43)."""
from app.domain.intents import extract_intent, resolve_context


def test_search_jobs_full():
    d = extract_intent("find AI engineer jobs in Gurgaon")
    assert d["intent"] == "SEARCH_JOBS"
    assert d["entities"]["location"] == "gurgaon"
    assert "ai engineer" in (d["entities"]["keyword"] or "")


def test_filter_by_fit():
    d = extract_intent("only show 80+ fit")
    assert d["intent"] == "FILTER_JOBS"
    assert d["entities"]["fit_threshold"] == 80.0


def test_enrich_feed():
    d = extract_intent("analyze the top 10 jobs")
    assert d["intent"] == "ENRICH_FEED"
    assert d["entities"]["limit"] == 10

    d2 = extract_intent("score all jobs")
    assert d2["intent"] == "ENRICH_FEED"


def test_discover():
    d = extract_intent("scan for new jobs")
    assert d["intent"] == "DISCOVER_JOBS"

    d2 = extract_intent("discover jobs")
    assert d2["intent"] == "DISCOVER_JOBS"


def test_strong_matches():
    d = extract_intent("what are my strong matches")
    assert d["intent"] == "STRONG_MATCHES"


def test_explain():
    d = extract_intent("why is the AmEx one 66")
    assert d["intent"] == "EXPLAIN_DECISION"


def test_greeting_help():
    assert extract_intent("hi")["intent"] == "GREETING"
    assert extract_intent("what can you do")["intent"] == "HELP"


def test_48_hours_not_misread_as_fit():
    d = extract_intent("find GenAI jobs posted in the last 48 hours")
    assert d["intent"] == "SEARCH_JOBS"
    assert d["entities"]["fit_threshold"] is None
    assert d["entities"]["posted_within_days"] == 2


def test_context_resolution():
    """'that one' resolves from conversation state (doc section 43)."""
    state = {"last_job_id": 42}
    entities = resolve_context("why did you reject that one", state)
    assert entities.get("job_id") == 42

    # no state -> no resolution
    assert resolve_context("why did you reject that one", {}) == {}


def test_unknown_stays_unknown():
    assert extract_intent("what is the weather")["intent"] == "UNKNOWN"
