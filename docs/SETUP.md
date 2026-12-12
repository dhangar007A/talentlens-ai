# Setup

## 1. Get API keys

| Key | Where | Notes |
|---|---|---|
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | https://developer.adzuna.com/signup -> Dashboard -> API Access Details | Free. Quotas are tight (see `docs/ADZUNA_API.md`). |
| `OPENAI_API_KEY` | https://platform.openai.com/api-keys | Add ~$5 credit under Billing. Set a monthly usage limit. A full run costs a few cents with a mini model. |
| `LANGSMITH_API_KEY` (optional) | https://smith.langchain.com -> Settings -> API Keys | Free tier. Traces every node, which is very useful for debugging and the demo. |

Check the model names available to your OpenAI account (Platform -> Models) and set `OPENAI_MODEL` /
`OPENAI_FALLBACK_MODEL` accordingly.

## 2. `.env` (never commit; copy from `.env.example`)

```dotenv
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
OPENAI_FALLBACK_MODEL=gpt-4o-mini
ADZUNA_APP_ID=
ADZUNA_APP_KEY=
ADZUNA_CACHE=1                      # dev: cache API responses on disk to save quota
ADZUNA_MAX_REQUESTS_PER_RUN=15
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=talent-market-scout
DEMO_ACCESS_CODE=                   # deployed app only
```

## 3. Local environment (Windows PowerShell)

```powershell
uv sync
uv run pytest -q
uv run python -m scout.cli "Data Analyst, Bangalore"
uv run python -m scout.cli "Engineer, Texas" --review-plan --approve
uv run uvicorn scout.api.main:app --reload          # http://localhost:8000  (API + built UI if frontend/dist exists)
cd frontend; npm install; npm run dev                # http://localhost:5173 (proxies /api to :8000)
uv run langgraph dev                                  # optional: LangGraph Studio view of the graph
```

## 4. Deploy (Render)

New Web Service -> connect the GitHub repo -> Docker runtime -> add env vars from `.env` (not `ADZUNA_CACHE`)
-> deploy. Free instances sleep when idle; first request takes ~1 min and in-memory runs/preferences reset.
