"""Seed Parth's complete Career Brain from resume + LinkedIn PDF + user answers.

Sources:
- Parth_Pahwa_Resume.pdf (Master document)
- Profile.pdf (LinkedIn export)
- Direct user answers (salary, notice, authorization, dates, title)

Run: cd apps/api && PYTHONPATH=. uv run --project ../.. python -m scripts.seed_profile
"""
import asyncio
import sys

from app.core.auth import hash_password
from app.core.logging import get_logger, setup_logging
from app.database.models.career import (
    AnswerBankItem,
    Candidate,
    Certification,
    Education,
    Evidence,
    Experience,
    Project,
    Skill,
)
from app.database.models.user import User
from app.db.session import dispose_engine, get_session_factory
from sqlalchemy import select
from sqlalchemy import text as sql_text

log = get_logger("seed_profile")

# ---------------------------------------------------------------------------
# SOURCED FROM RESUME + LINKEDIN + USER ANSWERS (nothing invented)
# ---------------------------------------------------------------------------

DRDO_RESTRICTION = (
    "General tech stack (RAG, LangGraph, local LLM serving, GPU optimization, document AI) is "
    "publicly discussable. Project-specific details, internal data, and non-public client "
    "information beyond 'DRDO environment' must not be shared in resumes or interviews."
)

# User cannot name the DRDO document platform publicly
PLATFORM_NAMING_RESTRICTION = (
    "The internal platform name must not be disclosed in resumes, applications, interviews, or "
    "outreach. Refer to it only as 'Production AI Document Processing Platform (DRDO)' or describe "
    "the work generically."
)

CANDIDATE = {
    "name": "Parth Pahwa",
    "current_role": "AI Data Science Engineer",  # user answer: LinkedIn title
    "profile": {
        "headline": "AI Engineer building Production GenAI & Agentic AI Systems",
        # salary: user answer 13-15-20
        "salary_min": 13,
        "salary_preferred": 15,
        "salary_stretch": 20,
        # locations: user answer — Delhi/Gurgaon first, Noida next, then Bangalore/Hyd/Pune; global remote open
        "target_locations_preferred": ["Delhi", "Gurgaon", "Gurugram"],
        "target_locations_secondary": ["Noida"],
        "target_locations_acceptable": ["Bangalore", "Hyderabad", "Pune"],
        "target_locations_remote": ["Remote India", "Remote Global"],
        "work_mode": "On-site / Hybrid preferred, Remote open",
        # target roles: user answer — any AI domain role
        "target_roles": [
            "AI Engineer", "GenAI Engineer", "Agentic AI Engineer", "LLM Engineer",
            "Applied AI Engineer", "AI/ML Engineer", "ML Engineer", "AI Product Engineer",
            "Data Scientist", "NLP Engineer", "Computer Vision Engineer", "AI Automation Engineer",
        ],
        "target_role_keywords": ["AI", "ML", "LLM", "GenAI", "Agentic AI", "Automation", "Data Science", "NLP", "CV"],
        "phone": "+91 7835938373",
        "email": "parthpahwa1301@gmail.com",
        "linkedin": "https://www.linkedin.com/in/parth-pahwa-4501982a8",
        "notice_period": "30 days",  # user answer
        # experience claim: user answer — "2.5 years" unless internships specifically excluded
        "years_of_experience": "2.5",
        "years_of_experience_fulltime_only": "0.5",
        "authorized": "Indian citizen, full work authorization in India, no sponsorship needed",
        "education_highlight": "BTech CSE (AI specialization), NIIT University; IIT Delhi AI Product Management & Leadership (Dec 2026 start)",
        "communication_strengths": "Theatre, public speaking, team leadership (President, Rangmanch NU — 25+ member society)",
        "areas_of_interest": [
            "Generative AI", "Agentic AI", "LLM Applications", "RAG", "AI Agents",
            "AI Engineering", "AI Product Development", "Intelligent Automation", "Production AI Systems",
        ],
    },
}

# Resume is the Master document; dates per user answer (EY: Jul–Dec 2025 everywhere)
EXPERIENCE = [
    {
        "employer": "Ally Wiredsoft Solutions",
        "title": "AI Data Science Engineer",  # user answer: LinkedIn title
        "location": "DRDO, New Delhi (On-site)",
        "start_date": "2026-08",
        "end_date": None,
        "is_current": True,
        "summary": (
            "Deployed at Defence Research and Development Organisation (DRDO), Ministry of Defence, "
            "Government of India. Own end-to-end development of production AI systems on on-premise GPU "
            "infrastructure — problem definition, AI architecture, model selection, local LLM serving, "
            "LangGraph/LangChain agentic orchestration, RAG, HITL validation, self-correction, backend "
            "APIs and React interfaces, production deployment and support. Re-engineered document-"
            "processing workflows using GPU/CPU parallelism, concurrent page/block execution and worker "
            "orchestration, reducing representative 20-page processing from ~30 minutes to a few minutes."
        ),
    },
    {
        "employer": "Eucloid Data Solutions",
        "title": "Data Analyst",
        "location": "Gurugram (On-site)",
        "start_date": "2026-01",
        "end_date": "2026-06",
        "is_current": False,
        "summary": (
            "Client-facing analytics for a Fortune 500 global electronics client — recurring dashboards, "
            "analyses and executive-ready insights. Independently automated a highly manual reporting "
            "workflow using Python, reducing ~8-9 hours of recurring effort to ~2 seconds. Built an Agentic "
            "AI lead-qualification POC using LangGraph and structured SQL-backed pipelines (urgency/"
            "affordability/intent scoring, hot/warm/cold classification). Owned monthly business review "
            "delivery (Apache Superset SQL, Adobe Analytics); rebuilt data segments and reporting "
            "infrastructure during a live server-side migration crisis."
        ),
    },
    {
        "employer": "Ernst & Young LLP (EY)",
        "title": "AI/ML Intern",
        "location": "New Delhi (On-site)",
        "start_date": "2025-07",  # user answer: Jul 2025 everywhere
        "end_date": "2025-12",    # user answer: Dec 2025 everywhere
        "is_current": False,
        "summary": (
            "'AI Interventions in Government and Public Sector' project. Developed AI/ML and LLM "
            "applications spanning neural-network model training/inference, fine-tuning, system prompting "
            "and RAG, including citation-aware multilingual chatbot solutions integrated through Django "
            "REST APIs and React. Completed 10+ industry-level courses (deep learning, GenAI, RAG, CUDA). "
            "Supplementary initiatives: customer sentiment classification, demand forecasting, real-time "
            "image recognition using accelerated GPU computing. Policy research on digital transformation (TTDF)."
        ),
    },
]

PROJECTS = [
    {
        "name": "CareerOS — Personal AI Career Operating System",
        "role": "Sole architect & developer",
        "description": (
            "Conversational, local-first AI career manager that discovers jobs, scores them against real "
            "experience, explains every decision, and prepares applications — with human approval gates for "
            "consequential actions. Multi-agent architecture (orchestrator + hunter/analyst/resume/application "
            "agents), LangGraph workflows, evidence-grounded generation (every candidate-facing claim retrieved "
            "from an Evidence Bank via pgvector semantic search), FastAPI + React dashboard with live agent "
            "activity, JWT auth, and full audit logging of every agent action."
        ),
        "technologies": ["Python", "FastAPI", "LangGraph", "React", "TypeScript", "PostgreSQL", "pgvector", "Docker", "JWT Auth", "Alembic", "bge-m3 Embeddings", "GLM LLM"],
        "context": "Personal project (ongoing)",
        "featured": True,
    },
    {
        "name": "Production AI Document Platform",
        "role": "End-to-end owner (production AI document platform)",
        "description": (
            "Production AI document-processing platform at DRDO: local LLM inference, agentic orchestration "
            "via LangGraph, RAG over document corpora, OCR + translation pipelines, human-in-the-loop "
            "validation, GPU/CPU-optimized parallel processing (20 pages: ~30 min -> minutes)."
        ),
        "technologies": ["Python", "LangGraph", "RAG", "vLLM/local LLM", "OCR", "FastAPI", "Django", "SQL", "Docker", "Linux", "PyTorch", "Transformers", "GPU/CPU optimization"],
        "context": "Ally Wiredsoft @ DRDO",
        "featured": False,
    },
    {
        "name": "SOC Analyst Assistant",
        "role": "Architect & full-stack developer",
        "description": (
            "Multi-user, full-stack agentic cybersecurity investigation platform enabling SOC analysts to "
            "investigate incidents via natural language. Integrated ~63 structured tools across Wazuh/"
            "Elasticsearch, OpenCTI, endpoint telemetry, malware intelligence and MITRE ATT&CK — tool-"
            "grounded investigations, threat-intel lookups, host analysis, automated HTML incident reports."
        ),
        "technologies": ["Python", "FastAPI", "LLM Agents", "React", "Docker", "Linux", "Elasticsearch/Wazuh", "OpenCTI"],
        "context": "Featured project (resume)",
        "featured": False,
    },
    {
        "name": "Agentic Lead Qualification POC",
        "role": "Developer",
        "description": (
            "Agentic AI proof of concept for lead qualification: LangGraph orchestration over structured "
            "SQL-backed pipelines analysing sales transcripts, generating urgency/affordability/intent "
            "scores, classifying leads hot/warm/cold."
        ),
        "technologies": ["LangGraph", "SQL", "Python", "Agentic AI"],
        "context": "Eucloid Data Solutions",
        "featured": False,
    },
    {
        "name": "Government Chatbot (AI Interventions in Government & Public Sector)",
        "role": "Developer",
        "description": (
            "Cross-stack AI chatbot for government/public-sector applications: React frontend, Django REST "
            "backend, LLM query handling, RAG with citations, multilingual support for citizen engagement."
        ),
        "technologies": ["React", "Django", "LLM", "RAG", "Fine-tuning"],
        "context": "EY",
        "featured": False,
    },
    {
        "name": "Data Enrichment Pipelines (Fortune 500 account)",
        "role": "Developer",
        "description": (
            "LLM-powered data enrichment pipelines (Python + n8n) enriching raw Bronze-layer data into "
            "structured Silver tables; Python automation reducing a 4-5 hour manual reporting workflow to minutes."
        ),
        "technologies": ["Python", "n8n", "LLM", "SQL"],
        "context": "Eucloid Data Solutions",
        "featured": False,
    },
]

SKILLS = [
    # (name, category, proficiency, years) — proficiency from resume framing; conservative
    ("Python", "Programming", "expert", "7"),
    ("SQL", "Data", "advanced", "6"),
    ("FastAPI", "Backend", "advanced", "2"),
    ("Django", "Backend", "advanced", "2"),
    ("REST APIs", "Backend", "advanced", "2.5"),
    ("React", "Frontend", "intermediate", "2"),
    ("LangGraph", "AI Systems", "advanced", "1.5"),
    ("LangChain", "AI Systems", "advanced", "1.5"),
    ("RAG", "LLM/GenAI", "advanced", "1.5"),
    ("Agentic AI", "AI Systems", "advanced", "1.5"),
    ("LLMs", "LLM/GenAI", "advanced", "2"),
    ("Prompt Engineering", "LLM/GenAI", "advanced", "2"),
    ("Fine-tuning", "LLM/GenAI", "intermediate", "1.5"),
    ("Structured Outputs", "LLM/GenAI", "advanced", "1.5"),
    ("Local LLM Serving", "LLM/GenAI", "advanced", "1"),
    ("vLLM", "Infrastructure", "advanced", "1"),
    ("Transformers", "LLM/GenAI", "advanced", "2"),
    ("PyTorch", "ML/DL", "advanced", "4"),
    ("Machine Learning", "ML/DL", "advanced", "6"),
    ("Deep Learning", "ML/DL", "advanced", "5"),
    ("Computer Vision", "ML/DL", "intermediate", "5"),
    ("NLP", "ML/DL", "advanced", "5"),
    ("CUDA", "Infrastructure", "intermediate", "1.5"),
    ("GPU Computing", "Infrastructure", "advanced", "1.5"),
    ("Docker", "DevOps", "advanced", "2"),
    ("Linux", "DevOps", "advanced", "2.5"),
    ("Git", "Tooling", "advanced", "6"),
    ("On-premise AI Infrastructure", "Infrastructure", "advanced", "1"),
    ("HITL Workflows", "AI Systems", "advanced", "1"),
    ("AI Evaluation", "AI Systems", "intermediate", "1.5"),
    ("Model Selection", "AI Systems", "advanced", "1.5"),
    ("Parallel Processing", "Systems", "advanced", "1"),
    ("Observability", "Enterprise AI", "intermediate", "1"),
    ("AI Governance", "Enterprise AI", "intermediate", "1"),
    ("Responsible AI", "Enterprise AI", "intermediate", "1"),
    ("PowerBI", "Data", "intermediate", "1"),
    ("Apache Superset", "Data", "intermediate", "0.5"),
    ("Adobe Analytics", "Data", "intermediate", "0.5"),
    ("n8n", "Automation", "intermediate", "0.5"),
]

CERTIFICATIONS = [
    ("Databricks Certified Generative AI Engineer", "Databricks", None),
    ("Databricks Certified Data Engineer Associate", "Databricks", None),
    ("NVIDIA DLI: Fundamentals of Accelerated Computing with CUDA Python", "NVIDIA", None),
    ("NVIDIA DLI: Generative AI", "NVIDIA", None),
    ("NVIDIA DLI: Transformer-Based NLP", "NVIDIA", None),
    ("NVIDIA DLI: Building RAG Agents", "NVIDIA", None),
    ("NVIDIA DLI: Deep Learning", "NVIDIA", None),
    ("LangChain Essentials - Python", "LangChain", None),
    ("LangSmith Essentials", "LangChain", None),
    ("Building A Brain in 10 Minutes", "NVIDIA DLI", None),
    ("Python in AI", "NVIDIA DLI", None),
]

EDUCATION = [
    ("Indian Institute of Technology, Delhi", "Advanced Certificate in AI Product Management and Leadership", "AI Product Management", "2026", "2027"),
    ("NIIT University", "Bachelor of Technology - BTech", "Computer Science (AI specialization), CGPA 7.74/10", "2022", "2026"),
    ("Delhi Public School Rohini", "High School Diploma (Class 12, CBSE)", "Computer Science, 97.4%", "2021", "2022"),
]

# Evidence Bank: every claim grounded in resume/LinkedIn text, keyed by skill
EVIDENCE = [
    ("RAG", "Built and worked with retrieval-augmented generation systems in production GenAI pipelines, including citation-aware multilingual chatbot solutions.", "Production AI Document Platform / Gov chatbot", "DRDO / EY", "advanced", ["RAG", "retrieval", "LLM"], True, None),
    ("LangGraph", "Built agentic orchestration with LangGraph — multi-step agent workflows, SQL-backed pipelines, production agentic systems.", "Production AI Document Platform / Lead Qual POC", "DRDO / Eucloid", "advanced", ["LangGraph", "agentic", "orchestration"], True, None),
    ("LangChain", "Hands-on LangChain development; LangChain Essentials certification; agent orchestration in production.", "Multiple", "DRDO / EY", "advanced", ["LangChain", "agents"], True, None),
    ("Local LLM Serving", "Local model serving and on-premise LLM inference (vLLM) on GPU infrastructure in a secure environment.", "Production AI Document Platform", "DRDO", "advanced", ["vLLM", "local LLM", "inference"], True, DRDO_RESTRICTION + " " + PLATFORM_NAMING_RESTRICTION),
    ("GPU Optimization", "GPU/CPU parallelism, concurrent page/block execution and worker orchestration — reduced 20-page document processing from ~30 minutes to a few minutes; 100-page workflows in ~2-3 minutes.", "Production AI Document Platform", "DRDO", "advanced", ["GPU", "parallelism", "optimization"], True, DRDO_RESTRICTION + " " + PLATFORM_NAMING_RESTRICTION),
    ("Document AI", "Re-engineered document-processing workflows end-to-end: OCR, translation, parallel execution, worker orchestration.", "Production AI Document Platform", "DRDO", "advanced", ["document processing", "OCR", "translation"], True, DRDO_RESTRICTION + " " + PLATFORM_NAMING_RESTRICTION),
    ("Agentic AI", "Production agentic systems: tool-using agents, structured tool interfaces (~63 tools in SOC Assistant), HITL validation, self-correction.", "SOC Analyst Assistant / Production AI Document Platform", "Personal / DRDO", "advanced", ["agents", "tools", "HITL"], True, None),
    ("Backend Engineering", "Production backend APIs with FastAPI/Django, SQL databases, Docker, Linux deployment.", "Multiple", "DRDO / EY", "advanced", ["FastAPI", "Django", "backend"], True, None),
    ("Automation", "Python automation reducing ~8-9 hours of recurring manual reporting effort to ~2 seconds; n8n LLM-powered enrichment pipelines.", "Eucloid", "Eucloid", "advanced", ["automation", "python", "n8n"], True, None),
    ("Analytics", "Fortune 500 client analytics: recurring dashboards, Apache Superset SQL, Adobe Analytics, monthly business reviews end-to-end.", "Eucloid", "Eucloid", "advanced", ["analytics", "dashboards", "SQL"], True, None),
    ("Fine-tuning", "Neural-network fine-tuning, system prompting and model training/inference for LLM applications.", "Gov chatbot", "EY", "intermediate", ["fine-tuning", "training"], True, None),
    ("Computer Vision", "Real-time image recognition for medical diagnostics and agricultural monitoring using accelerated GPU computing; CNN classification projects.", "EY / Labmentix", "EY", "intermediate", ["computer vision", "CNN", "GPU"], True, None),
    ("Chatbots", "Cross-stack chatbot systems: React frontend, Django REST backend, LLM dynamic query handling, multilingual + citations.", "Gov chatbot", "EY", "advanced", ["chatbot", "LLM", "React"], True, None),
    ("AI Policy & Governance", "Policy research on digital transformation in the public sector (TTDF); responsible AI, guardrails, AI governance coursework and practice.", "EY", "EY", "intermediate", ["AI policy", "governance", "responsible AI"], True, None),
    ("Leadership", "Led 25+ member theatre society (President, Rangmanch NU, 5+ competition wins); led Digital Design and PR teams for 20+ large-scale events engaging 1,000+ participants.", "Rangmanch NU / ingeNUity Fest", "NIIT University", "advanced", ["leadership", "team management", "public speaking"], True, None),
    ("Data Engineering", "Databricks Certified Data Engineer Associate; LLM-powered enrichment pipelines Bronze->Silver; structured SQL-backed data pipelines.", "Eucloid / Certs", "Eucloid", "advanced", ["data engineering", "Databricks", "SQL"], True, None),
    ("Cybersecurity AI", "Agentic cybersecurity investigation platform integrating Wazuh/Elasticsearch, OpenCTI, endpoint telemetry, malware intelligence, MITRE ATT&CK (~63 tools).", "SOC Analyst Assistant", "Personal", "advanced", ["security", "SOC", "threat intelligence"], True, None),
    ("System Design", "Designed and built an end-to-end multi-agent system: orchestrator + specialized agents, LangGraph stateful workflows, pgvector retrieval, JWT auth, audit logging, permission-gated tool execution with human approval gates.", "CareerOS", "Personal", "advanced", ["system design", "multi-agent", "orchestration"], True, None),
]

RESUME_BULLETS = {
    "RAG": ["Built citation-aware RAG chatbot solutions integrated through Django REST APIs and React"],
    "GPU Optimization": ["Reduced 20-page document processing from ~30 minutes to a few minutes via GPU/CPU parallelism and worker orchestration"],
    "Automation": ["Automated recurring reporting workflow, reducing ~8-9 hours of manual effort to ~2 seconds"],
}

ANSWERS = [
    # (question, answer, type, source, confidence)
    ("Are you authorized to work in India?", "Yes — Indian citizen with full work authorization in India. No sponsorship required.", "short", "user_answer", 100),
    ("Do you require sponsorship?", "No.", "short", "user_answer", 100),
    ("What is your notice period?", "30 days.", "short", "user_answer", 100),
    ("How many years of experience do you have?", "2.5 years of cumulative industry experience (including internships); current full-time role ~6 months.", "short", "user_answer", 100),
    ("What is your current CTC / salary?", "[USER TO FILL — never guess]", "short", "pending", 0),
    ("What are your salary expectations?", "13-15 LPA minimum; 15+ preferred depending on role and stack.", "short", "user_answer", 95),
    ("Are you willing to relocate?", "Open to Delhi NCR (Delhi/Gurgaon/Noida) primarily; Bangalore, Hyderabad and Pune also acceptable; open to global remote roles.", "short", "user_answer", 95),
    ("Have you worked with LLMs?", "Yes — 2 years across production LLM applications: RAG, fine-tuning, structured outputs, local LLM serving (vLLM), agentic orchestration.", "short", "resume", 100),
    ("Have you worked with RAG?", "Yes — production RAG systems including citation-aware multilingual chatbots and document pipelines.", "short", "resume", 100),
    ("Have you worked with LangGraph/LangChain?", "Yes — production agentic orchestration (LangGraph) across DRDO, Eucloid and personal projects; LangChain Essentials certified.", "short", "resume", 100),
    ("Describe your Generative AI experience.", "I build production GenAI systems end-to-end: at DRDO I own AI systems spanning local LLM serving, LangGraph agentic orchestration, RAG and HITL validation on on-premise GPU infrastructure. At EY I developed LLM applications (fine-tuning, prompting, RAG) including a citation-aware multilingual government chatbot on Django REST + React. I've also built agentic tooling — a SOC analyst assistant integrating ~63 structured tools across Wazuh, OpenCTI and MITRE ATT&CK.", "long", "resume+linkedin", 95),
    ("Why do you want to join this company?", "[TAILOR PER APPLICATION — grounded in JD analysis + company research]", "long", "template", 50),
    ("Describe a challenging technical project.", "Re-engineering document-processing workflows at DRDO: moved from ~30 minutes per 20-page document to minutes by designing GPU/CPU parallel page/block execution and worker orchestration — while serving LLMs locally on on-premise infrastructure and keeping human-in-the-loop validation in the loop.", "long", "resume", 95),
    ("Describe a project you built end-to-end.", "CareerOS — a personal AI career operating system: a conversational agent that discovers jobs, scores them against my real experience, explains every recommendation, and prepares applications with human approval gates. Multi-agent architecture on LangGraph, evidence-grounded generation (every claim retrieved from an evidence bank via pgvector), FastAPI + React, full audit logging.", "long", "personal_project", 95),
]

PREFERENCES = [
    ("avoid_roles", "SOC Analyst (pure)", {"reason": "manual security ops, not AI building"}, "user"),
    ("avoid_roles", "Pure frontend", {"reason": "not AI-focused"}, "user"),
    ("avoid_roles", "Data entry / generic support", {"reason": "no AI component"}, "user"),
    ("industries", "AI/GenAI product companies", {"preference": "high"}, "user"),
    ("industries", "Defence/GovTech AI", {"preference": "positive — current domain"}, "user"),
    ("industries", "IT Services AI practices", {"preference": "acceptable"}, "user"),
    ("companies", "Startups", {"acceptable": True}, "user"),
    ("companies", "Enterprise/Enterprise AI labs", {"acceptable": True}, "user"),
    ("style", "Communication", {"tone": "confident, concise, not desperate", "basis": "theatre + public speaking background"}, "user"),
]


async def seed() -> None:
    setup_logging("INFO")
    factory = get_session_factory()
    async with factory() as db:
        # pgvector HNSW index
        await db.execute(sql_text(
            "CREATE INDEX IF NOT EXISTS ix_evidence_embedding ON evidence USING hnsw (embedding vector_cosine_ops)"
        ))

        user = (await db.execute(select(User).where(User.username == "parth"))).scalar_one_or_none()
        if user is None:
            user = User(username="parth", password_hash=hash_password("careeros"), full_name="Parth Pahwa")
            db.add(user)
            await db.flush()
            log.info("created user", username="parth")
        uid = user.id

        # --- wipe previous career data for clean reseed (idempotent) ---
        for model in (Evidence, AnswerBankItem, Certification, Education, Project, Experience, Candidate):
            rows = (await db.execute(select(model).where(model.user_id == uid))).scalars().all()
            for r in rows:
                await db.delete(r)
        await db.flush()

        # --- candidate profile ---
        db.add(Candidate(user_id=uid, name=CANDIDATE["name"], current_role=CANDIDATE["current_role"], profile=CANDIDATE["profile"]))

        # --- experience ---
        exp_map = {}
        for e in EXPERIENCE:
            row = Experience(user_id=uid, **e)
            db.add(row)
            await db.flush()
            exp_map[e["employer"]] = row.id

        # --- projects (link to experience where applicable) ---
        exp_link = {"Production AI Document Platform": "Ally Wiredsoft Solutions", "SOC Analyst Assistant": "Ally Wiredsoft Solutions",
                    "Agentic Lead Qualification POC": "Eucloid Data Solutions",
                    "Government Chatbot (AI Interventions in Government & Public Sector)": "Ernst & Young LLP (EY)",
                    "Data Enrichment Pipelines (Fortune 500 account)": "Eucloid Data Solutions"}
        for p in PROJECTS:
            p_data = {k: v for k, v in p.items() if k != "context"}
            db.add(Project(user_id=uid, experience_id=exp_map.get(exp_link.get(p["name"], "")), **p_data))

        # --- skills ---
        for name, category, proficiency, years in SKILLS:
            db.add(Skill(user_id=uid, name=name, category=category, proficiency=proficiency, years=float(years)))

        # --- certifications ---
        for name, issuer, date in CERTIFICATIONS:
            db.add(Certification(user_id=uid, name=name, issuer=issuer, issue_date=date))

        # --- education ---
        for inst, degree, field, sy, ey in EDUCATION:
            db.add(Education(user_id=uid, institution=inst, degree=degree, field=field, start_year=sy, end_year=ey))

        # --- evidence bank ---
        for skill, evidence, project, context, proficiency, keywords, verified, restrictions in EVIDENCE:
            db.add(Evidence(
                user_id=uid, skill=skill, evidence=evidence, project=project, context=context,
                proficiency=proficiency, keywords=keywords, verified=verified, restrictions=restrictions,
                confidence=95 if verified else 60, source="resume+linkedin",
                resume_bullets=RESUME_BULLETS.get(skill, []),
            ))

        # --- answer bank ---
        for question, answer, atype, source, confidence in ANSWERS:
            db.add(AnswerBankItem(user_id=uid, question=question, answer=answer, answer_type=atype,
                                  source=source, confidence=confidence, verified=confidence >= 90))

        # --- preferences ---
        for category, key, value, source in PREFERENCES:
            from app.database.models.career import CandidatePreference
            db.add(CandidatePreference(user_id=uid, category=category, key=key, value=value, source=source))

        await db.commit()

        # --- embed all evidence rows ---
        from app.database.models.career import Evidence as Ev
        from app.intelligence.embeddings.service import embed_texts

        rows = (await db.execute(select(Ev).where(Ev.user_id == uid))).scalars().all()
        texts = [
            f"{r.skill}: {r.evidence} | context: {r.context or ''} | project: {r.project or ''} | keywords: {', '.join(r.keywords or [])}"
            for r in rows
        ]
        try:
            vectors = await embed_texts(texts)
            for row, vec in zip(rows, vectors):
                await db.execute(
                    sql_text("UPDATE evidence SET embedding = :vec WHERE id = :id"),
                    {"vec": str(vec), "id": row.id},
                )
            await db.commit()
            log.info("evidence embedded", count=len(rows))
        except Exception as e:  # noqa: BLE001
            log.warning("embedding skipped", error=str(e))

        print(f"Seeded profile for user 'parth' (id={uid}):")
        print(f"  experience={len(EXPERIENCE)} projects={len(PROJECTS)} skills={len(SKILLS)}")
        print(f"  certifications={len(CERTIFICATIONS)} education={len(EDUCATION)}")
        print(f"  evidence={len(EVIDENCE)} answers={len(ANSWERS)} preferences={len(PREFERENCES)}")

    await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(seed()))
