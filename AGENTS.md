# AGENTS.md: Talent Market Scout Agent

Instructions for any AI coding agent working in this repo. Read this first, then the doc relevant to your task.

## What we are building

A human-in-the-loop **LangGraph** agent that turns a hiring request (e.g. "Data Analyst, Bangalore") into an
evidence-backed **talent market brief**: posting volume, pay (median + middle 50%), top skills, and a hiring
outlook (Favourable / Competitive / Hard to fill). Data comes from the **Adzuna** jobs API. LLM is **OpenAI**.
Served by **FastAPI** with a small **React (Vite + TS)** frontend, deployed as one Docker container.

This is a 3-day technical assessment for Joveo. The author must be able to explain every line in a live interview,
so prefer clear, explicit code over clever abstractions.

## Source-of-truth docs (read before changing behaviour)

| Doc | Use it for |
|---|---|
| `docs/SPEC.md` | Requirements checklist mapped to the evaluation rubric. Tick items as they land. |
| `docs/ARCHITECTURE.md` | Graph, state schema (field by field), nodes, routing, HITL, schemas, API contract. |
| `docs/IMPLEMENTATION_PLAN.md` | Phased build order with acceptance criteria. Work phase by phase. |
| `docs/DECISIONS.md` | Why things are the way they are. Append a new entry when you make a design choice. |
| `docs/ADZUNA_API.md` | Jobs API endpoints, params, response fields, quotas, quirks. |
| `docs/SETUP.md` | Keys, environment, run commands. |

If code and docs disagree, fix whichever is wrong in the same change. Never leave them out of sync.

## Stack

- Python 3.12, `uv` for env + deps, `pyproject.toml`
- `langgraph` (1.x), `langchain-core`, `langchain-openai`, `pydantic` v2, `pydantic-settings`
- `httpx` + `tenacity` for the Adzuna client
- `fastapi` + `uvicorn` for the API; `frontend/` is Vite + React + TypeScript
- `pytest` for tests, `ruff` for lint/format, `mypy` optional

## Commands (Windows PowerShell)

```powershell
uv sync                                   # install deps
uv run pytest -q                          # tests
uv run ruff check . ; uv run ruff format . # lint + format
uv run python -m scout.cli "Data Analyst, Bangalore"   # CLI run
uv run uvicorn scout.api.main:app --reload             # API on :8000
cd frontend ; npm install ; npm run dev                # UI on :5173
```

## Golden rules

1. **Must-haves first.** Never start a "good to have" until every MUST HAVE in `docs/SPEC.md` works end to end.
2. **Numbers come from code, words come from the LLM.** Counts, medians, percentiles, shares and skill counts are
   computed deterministically in `src/scout/analysis/`. The LLM extracts per-posting facts and writes prose
   around numbers it is given. It never invents a number.
3. **Routing decisions live in the graph** as conditional edges with named router functions, not hidden in node code.
4. **No side effects before `interrupt()`.** A node that interrupts is re-executed from the top on resume.
5. **Structured output only.** Every LLM output that feeds the program is a Pydantic model via
   `with_structured_output`. Never regex-parse free text from an LLM.
6. **Never crash the run.** External failures (Adzuna, OpenAI) are caught, recorded in state (`warnings` /
   `fetch_log`) and surfaced in the brief's run notes.
7. **Secrets:** only in `.env` (git-ignored). Update `.env.example` whenever a new variable is added.
8. **Never commit `Joveo_Talent_Agent_Assessment.pdf`** (assessment rule). It must stay in `.gitignore`.
9. **Verify library APIs against the installed version** (read the source in `.venv` or official docs) instead of
   relying on memory; LangGraph/LangChain APIs move fast.
10. Small, meaningful commits (Conventional Commits: `feat(graph): add clarify interrupt node`).
