# Talent Market Scout

A human-in-the-loop **LangGraph** agent that turns a hiring request (e.g. "Data Analyst, Bangalore") into an evidence-backed talent market brief: posting volume, pay (median + middle 50%), top skills, and a hiring outlook.

Numbers are computed in Python from live [Adzuna](https://developer.adzuna.com/) job postings. The LLM only extracts per-posting facts and writes wording around those numbers.

## Quick start

```powershell
# 1. Copy keys
copy .env.example .env   # then fill OPENAI_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY

# 2. Backend
uv sync
uv run pytest -q
uv run python -m scout.cli "Data Analyst, Bangalore"
uv run uvicorn scout.api.main:app --reload   # http://localhost:8000

# 3. UI (dev)
cd frontend
npm install
npm run dev   # http://localhost:5173  (proxies /api to :8000)
```

Ambiguous request (pauses for questions):

```powershell
uv run python -m scout.cli "Engineer, Texas" --answer "Software engineer" --answer "Austin"
```

Optional plan-review pause:

```powershell
uv run python -m scout.cli "Data Analyst, Bangalore" --review-plan --approve
```

## What you get

A `MarketBrief` as JSON + Markdown: summary, insights (each with confidence and evidence count), salary band, lead skills, hiring outlook, run notes, and source postings.

## Architecture

See `docs/ARCHITECTURE.md` (graph, state, HITL). Design choices live in `docs/DECISIONS.md`.

## Deploy

The `Dockerfile` builds the Vite UI and serves it from FastAPI. On [Render](https://render.com): New Web Service → Docker → set env vars from `.env.example` (do **not** enable `ADZUNA_CACHE` on the free instance). Set `DEMO_ACCESS_CODE` so strangers cannot spend your API quota. Free instances sleep when idle; in-memory checkpoints and preferences reset on restart.

## Known limitations

- Adzuna descriptions are ~500-character snippets, so skill shares are lower bounds.
- India salary disclosure is thin; pay bands there often have Low confidence.
- The hiring outlook is a transparent demand-side heuristic (job ads, not talent supply).
- `InMemorySaver` / `InMemoryStore` do not survive process restart.
