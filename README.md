# Talent Market Scout

A human-in-the-loop **LangGraph** agent that turns a hiring request (e.g. "Data Analyst, Bangalore") into an evidence-backed talent market brief: posting volume, pay (median + middle 50%), top skills, and a hiring outlook.

Numbers are computed in Python from live [Adzuna](https://developer.adzuna.com/) job ads. The LLM extracts per-posting facts and writes wording; it never invents a statistic.

**Live demo:** [https://talentlens-ai-mssi.onrender.com/](https://talentlens-ai-mssi.onrender.com/)

[Architecture](docs/ARCHITECTURE.md) · [Write-up](docs/WRITEUP.md) · [Decisions](docs/DECISIONS.md) · [Samples](samples/)

## Graph

```mermaid
flowchart TD
    START([START]) --> load_prefs[load_preferences]
    load_prefs --> intake[intake]
    intake -->|not clear, rounds less than 2| clarify[[clarify interrupt]]
    intake -->|no role / unsupported country| reject[reject_request]
    reject --> END
    clarify --> intake
    intake -->|clear| plan[plan_search]
    plan -->|review_plan True| review[[review_plan interrupt]]
    plan -->|default| fetch_agent
    review --> fetch_agent[fetch_agent]
    fetch_agent -->|tool calls| tools[search_jobs]
    tools --> fetch_agent
    fetch_agent -->|done| collect[collect_postings]
    collect -->|too few, retries less than 2| broaden[broaden_search]
    broaden --> fetch_agent
    collect -->|enough / fatal API error| prep[prepare_analysis]
    prep -->|Send batches| analyse[analyse_batch]
    analyse --> merge[merge_analysis]
    prep -->|zero postings| merge
    merge --> brief[write_brief]
    brief --> finalize[finalize]
    finalize --> END([END])
```

## Quick start

```powershell
copy .env.example .env   # fill OPENAI_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY
uv sync
uv run pytest -q
uv run python -m scout.cli "Data Analyst, Bangalore"
uv run python -m scout.cli "Engineer, Texas" --answer "Software engineer" --answer "Austin"
uv run uvicorn scout.api.main:app --reload          # http://localhost:8000
cd frontend; npm install; npm run dev               # http://localhost:5173
```

Optional plan review: `--review-plan --approve`. UI checkbox does the same.

## How it works

- **Typed state** (`src/scout/state.py`): each field has an explicit reducer. Nested values are Pydantic models.
- **Two required routers** (`src/scout/graph/routing.py`): is the request clear? Are there enough postings?
- **Pauses** use `interrupt()` with no I/O beforehand; resume with `Command(resume=...)` on the same `thread_id`. Vague answers loop back to intake (max 2 rounds).
- **Adzuna** is a LangChain `@tool` bound to the model. The model chooses queries and page depth; location/country/date come from the search plan.
- **Analysis** is deterministic (`src/scout/analysis/`). Confidence and outlook ratings are rules (D9, D10). `finalize` drops any LLM sentence that contains a number not in the evidence.

## Output

JSON + Markdown (`brief.json` / `brief.md`): summary, insights with confidence + evidence count, salary band (annual, one currency), lead skills, one hiring outlook, run notes, source postings.

| Outlook | Rule of thumb |
|---|---|
| Hard to fill | score ≥ 3 (high demand share, very fresh ads, pay premium, senior-heavy, crowded) |
| Competitive | score 1–2, or fewer than 10 postings (neutral default) |
| Favourable | score ≤ 0 |

## Edge cases

| Case | What happens |
|---|---|
| > 200 postings | `Send` batches of 50 in parallel |
| Niche / zero postings | Broaden location + window twice, then a Low-confidence brief |
| Vague answers twice | Re-ask once, then proceed with assumptions |
| Unsupported country (e.g. Dubai) | Clarify, then clean reject — no search |
| 401 / 429 / 5xx / timeout | Recorded in `fetch_log`; no crash; Low-confidence brief if anything was fetched |
| LLM malformed JSON | Retry → fallback model → per-node template |

## Deploy

`Dockerfile` builds the Vite UI into the FastAPI image. Render: Docker runtime, env from `.env.example`, set `DEMO_ACCESS_CODE`, leave `ADZUNA_CACHE` off. Free instances sleep; in-memory checkpoints/preferences reset.

Live demo: [https://talentlens-ai-mssi.onrender.com/](https://talentlens-ai-mssi.onrender.com/) · Demo script: `docs/DEMO_SCRIPT.md`

## Known limitations

- Adzuna descriptions are ~500-character snippets, so skill shares are lower bounds.
- India salary disclosure is thin; those pay bands are often Low confidence.
- Outlook measures **demand** (job ads), not talent supply.
- `InMemorySaver` / `InMemoryStore` do not survive process restart.
- Confidence and outlook thresholds are documented judgement calls, not fitted models.
