"""Resume tailoring tests (Sprint 6, doc sections 7, 16, 17).

Invariants:
1. ATS validation exists and scores
2. diff detects section changes
3. candidate block comes from Career Brain (never LLM)
"""
from app.career.resume.generator import _ats_validate, diff_vs_master
from app.career.resume.renderer import render_docx


def test_ats_validate_scores_keyword_coverage():
    job = type("J", (), {"description": "Python, RAG, LLM, LangGraph required. Docker, FastAPI."})()
    content = {"summary": "AI engineer", "experience": [{"employer": "X", "bullets": ["python rag llm langgraph docker fastapi"]}], "skills": {"A": ["python"]}}
    score = _ats_validate(content, job)
    assert 60 <= score <= 100


def test_ats_validate_structure_bonus():
    job = type("J", (), {"description": ""})()
    empty = {}
    full = {"summary": "s", "experience": [{"e": 1}], "skills": {"a": ["x"]}}
    assert _ats_validate(full, job) > _ats_validate(empty, job)


def test_diff_detects_summary_change():
    master = {"summary": "generic", "skills_flat": ["python", "sql"], "experience": []}
    tailored = {"summary": "tailored for the job", "skills": {"A": ["python", "sql"]}, "experience": []}
    diff = diff_vs_master(master, tailored)
    sections = [c["section"] for c in diff["changes"]]
    assert "summary" in sections


def test_diff_detects_skill_changes():
    master = {"summary": "same", "skills_flat": ["python"], "experience": []}
    tailored = {"summary": "same", "skills": {"A": ["python", "langgraph"]}, "experience": []}
    diff = diff_vs_master(master, tailored)
    skill_changes = [c for c in diff["changes"] if c.get("section") == "skills"]
    assert any("langgraph" in str(c) for c in skill_changes)


def test_render_docx_creates_file(tmp_path):
    content = {
        "candidate": {"name": "Parth Pahwa", "current_role": "AI Engineer",
                      "contact": {"phone": "123", "email": "a@b.c"}},
        "summary": "AI engineer summary",
        "skills": {"Programming": ["Python", "SQL"]},
        "experience": [{"employer": "X", "title": "AI Engineer", "dates": "2024 – Present", "bullets": ["Did AI things"]}],
        "projects": [{"name": "CareerOS", "tech": ["FastAPI"], "bullets": ["Built it"]}],
        "certifications": ["Databricks GenAI"],
        "education": [{"institution": "NU", "degree": "BTech", "years": "2022-2026"}],
    }
    out = tmp_path / "test_resume.docx"
    render_docx(content, out)
    assert out.exists()
    assert out.stat().st_size > 1000

    # verify content
    from docx import Document

    doc = Document(str(out))
    texts = [p.text for p in doc.paragraphs if p.text.strip()]
    assert any("PARTH PAHWA" in t for t in texts)
    assert any("AI ENGINEER SUMMARY" in t.upper() or "SUMMARY" in t.upper() for t in texts)
