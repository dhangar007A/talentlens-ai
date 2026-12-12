# Implementation Plan

Work **one phase at a time, one Cursor chat per phase**. Start each chat with:
`@AGENTS.md @docs/ARCHITECTURE.md @docs/IMPLEMENTATION_PLAN.md Implement Phase N.` Use Plan mode first for
Phases 1, 2 and 4. Finish every phase with the `verify-milestone` skill and a commit.

Must-haves (Phases 0-3) come before any extra. If time runs short, cut from the bottom of Phase 4 first.

| Day | Phases | Outcome by end of day |
|---|---|---|
| Day 1 | 0, 1 | Graph skeleton runs end to end in the CLI: clarify pause, real Adzuna fetch, stub brief |
| Day 2 | 2, 3, 4a | Real analysis + structured brief + retries; API + UI handle both pauses |
| Day 3 | 4b, 5, 6 | Memory, deploy, edge-case hardening, samples, README, write-up, demo |

---

## Phase 0: Setup and data spike (≈1.5 h)

1. Get keys (see `docs/SETUP.md`): Adzuna app_id/app_key, OpenAI API key (+ $5 credit), optional LangSmith.
2. `git init`; `.gitignore` (`.env`, `.venv/`, `.cache/`, `__pycache__/`, `node_modules/`, `frontend/dist/`,
   `*.pdf`). **Confirm the assessment PDF is ignored before the first commit.**
3. `uv init` -> `pyproject.toml` with `src/scout` package; add deps; `.env.example`.
4. **Spike script** `scripts/adzuna_spike.py`: call search for `Data Analyst / Bangalore / in` and
   `Software Engineer / Texas / us`; save raw JSON to `tests/fixtures/`. Record in `docs/ADZUNA_API.md`:
   counts, salary disclosure rate, predicted-salary share, description length, hourly-looking values.

**Done when:** keys work, fixtures saved, quirks documented, first commit pushed to a public GitHub repo.

## Phase 1: Skeleton end to end (MUST HAVE core) (≈5 h)

1. `config.py` (pydantic-settings), `schemas/` (request, plan, posting, brief, a minimal first version of each).
2. `state.py` with reducers (`merge_postings`, `add_messages`, `operator.add`).
3. `tools/adzuna_client.py`: httpx, timeouts, tenacity retry on 429/5xx/timeout, throttle, dev disk cache,
   typed errors. `tools/jobs_tool.py`: `@tool search_jobs(...)` with `content_and_artifact`.
4. Nodes: `intake`, `clarify` (interrupt), `plan_search`, `fetch_agent` + `ToolNode`, `collect_postings`,
   stub `write_brief` (counts only).
5. `graph/builder.py` with `build_graph(checkpointer=None, store=None)` + `routing.py` (router #1 + fetch loop).
6. `cli.py`: run -> if `__interrupt__`, prompt in terminal -> `Command(resume=...)` -> loop until done.
7. `langgraph.json` so the graph opens in LangGraph Studio (`uv run langgraph dev`), which is useful for the demo.

**Done when:** `"Engineer, Texas"` pauses with questions, resumes on the same thread, fetches real postings;
`"Data Analyst, Bangalore"` goes straight through. Unit tests for routers and dedupe pass.

## Phase 2: Coverage loop and analysis (≈4 h)

1. `route_after_coverage` + `broaden_search` ladder (max 2 retries, warning recorded when retries are exhausted).
2. Pure functions with unit tests **first**: `analysis/salary.py`, `skills.py`, `demand.py`.
   Test cases: hourly/monthly/annual, predicted salaries, min==max, no salary, Postgres/PostgreSQL, duplicate skills
   in one posting, zero postings.
3. `fan_out_batches` (Send) -> `analyse_batch` (structured `BatchExtraction`) -> `merge_analysis` -> `stats`.
4. Baseline call for outlook signals.

**Done when:** a niche request (e.g. "Underwater Welder, Leeds") triggers broaden x2 and finishes with a warning;
a broad request (> 200 postings) is batched in parallel; `stats` numbers match hand-checked fixture values.

## Phase 3: Brief, confidence, outlook, reliability (≈4 h)

1. Full `MarketBrief` schema with field descriptions; `write_brief` prompt (numbers supplied, never invented).
2. `analysis/confidence.py` + `analysis/outlook.py` (rule-based), applied in `finalize`; thresholds justified
   in `docs/DECISIONS.md`.
3. `render/markdown.py` (deterministic template) and JSON output; CLI writes both to `runs/<thread_id>/`.
4. `llm.py`: strict structured output, `.with_retry`, `.with_fallbacks`, deterministic last-resort brief.
5. Integration test of the whole graph with fake LLM + fixture-backed Adzuna client (no network).

**Done when:** all MUST HAVE items in `docs/SPEC.md` ticked; both sample requests produce sensible briefs.

## Phase 4: Extras

**4a (Day 2 evening): API + UI + plan review**
1. `review_plan` interrupt node + `route_after_plan` (toggle via runtime context).
2. FastAPI routes per `docs/ARCHITECTURE.md` §10; run the graph in a threadpool; consistent `RunResponse`.
3. Frontend (Vite + React + TS): request form -> progress -> clarification form -> plan review/edit form ->
   brief view (summary, insight cards with confidence badges, salary band, skills bar list, outlook badge,
   run notes, download JSON/MD). Optional: render `/api/graph` Mermaid.
4. Optional polish: SSE progress events.

**4b (Day 3 morning): memory + deploy**
1. `load_preferences` / save in `finalize` using LangGraph `Store` (InMemoryStore; persistent store if time).
   Demo: run 1 sets currency/country, run 2 uses it without asking.
2. Dockerfile (multi-stage: node build -> python slim), deploy to Render; env vars set in dashboard;
   simple abuse guard (`DEMO_ACCESS_CODE` and/or per-IP daily run cap) because the public link spends your API credit.

## Phase 5: Hardening (≈2 h)

Run and fix each case in `docs/SPEC.md` S6. Write tests for each failure path: Adzuna 429/timeout/401
(mock transport), unsupported country ("Engineer, Dubai"), gibberish request, vague answer twice, zero postings,
LLM malformed output (fake model raising).

## Phase 6: Deliverables (≈3 h)

1. `samples/` via the `run-sample-brief` skill (clear + ambiguous), committed with transcripts.
2. `README.md`, `docs/WRITEUP.md` (one page), graph diagram, known limitations.
   Use the `prepare-submission` skill.
3. Rehearse the live interview: 5 unseen role/location pairs across countries; fix what breaks.
4. Record a 2-3 min walkthrough (graph -> state -> HITL -> one live run -> design trade-offs).
5. Final check: repo public, no secrets (`git log -p | Select-String "sk-"`), PDF not committed, fresh-clone setup works.
