# CareerOS

Personal, local-first AI Career / Job Search Operating System.

**"Tell your CareerOS what you want. It figures out how to do it."**

A conversational AI career manager that discovers jobs, scores them against your real
experience, explains every decision, generates truthful tailored resumes, prepares
applications, and tracks everything — with human approval for consequential actions.

Built from `CareerOS_Master_Build_Document.txt` (the product specification).

## Architecture

```
React + TypeScript dashboard  (chat = control plane)
        │ REST + WebSocket
FastAPI  → Conversational Orchestrator (LangGraph)
        → Specialized agents (hunter, analyst, matcher, resume, application, …)
        → Tool registry with permission classes + audit logging
Postgres 16 + pgvector   ·   Model router → locally hosted LLM
```

## Layout (monorepo)

| Path | Purpose |
|---|---|
| `apps/web/` | React dashboard (chat, cards, approvals) |
| `apps/api/` | FastAPI app: routes, core (config/logging/model router), DB |
| `agents/` | Specialized agents (orchestrator, hunter, analyst, …) |
| `adapters/` | Job source adapters (greenhouse, lever, mock, …) |
| `intelligence/` | Scoring, JD extraction, retrieval, embeddings |
| `career/` | Profile, evidence bank, answer bank |
| `database/` | Shared models/migrations |
| `workflows/` | LangGraph workflows |
| `security/` | Permission layer |
| `browser/` | Playwright (later phase) |
| `tests/` | Unit / integration / workflow tests |

## Quick start (development)

```bash
cp .env.example .env          # then fill LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
make dev                      # db (Docker) + api (:8000) + web (:5173)
```

- **Immediate code changes on localhost**: Vite HMR for frontend, `uvicorn --reload`
  for backend. Only the database lives in Docker — nothing to rebuild.
- API docs: http://localhost:8000/docs · Web: http://localhost:5173

## Common commands

```bash
make dev        # start everything for development
make db         # database container only
make api        # API with auto-reload
make web        # Vite dev server with HMR
make test       # pytest
make lint       # ruff
```

## Status

- **All 11 phases complete** (Foundation → Career Brain → Job Discovery → Job Intelligence →
  Conversational Dashboard → Resume Intelligence → Application Preparation →
  ATS/Browser readiness → Outreach → Email Intelligence → Interview Agent →
  Learning/Optimization).
- **First MVP journey works end-to-end**: find jobs → score → explain → tailor → prepare →
  review → approve → apply via link → track → learn.
- 101 tests passing; evidence-grounded generation with DRDO restrictions enforced;
  human approval gates on all consequential actions.
- Remaining runtime integrations (not required for the core system): Gmail OAuth connector
  (email payloads already supported), SMTP auto-send, Workday tenant tuning.
