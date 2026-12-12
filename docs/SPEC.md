# SPEC: Requirements Checklist

Every requirement from the assessment, mapped to where it will live in code. Tick `[x]` only when it works
end to end and has a test or a sample run proving it. Weights are from the evaluation rubric.

## 1. Minimum bar (MUST HAVE). Failing any of these is a fail.

- [x] **M1** LangGraph `StateGraph` with a typed state schema explainable field by field. `src/scout/state.py`
- [x] **M2** Clarify pause uses `interrupt()` and resumes with `Command(resume=...)`. `graph/nodes/clarify.py`
- [x] **M3** Checkpointer (`MemorySaver` / `InMemorySaver`) so a paused run resumes on the same `thread_id`. `graph/builder.py`
- [x] **M4** Conditional edge #1: request clear? -> clarify **or** skip. `graph/routing.py::route_after_intake`
- [x] **M5** Conditional edge #2: enough postings? -> analyse **or** broaden + fetch again (max 2 retries). `graph/routing.py::route_after_coverage`
- [x] **M6** Adzuna exposed as a LangChain `@tool`, **bound to the model** (`bind_tools`); model decides the calls. `tools/jobs_tool.py`, `graph/nodes/fetch.py`
- [x] **M7** Brief produced via Pydantic models (`with_structured_output`), not parsed from free text. `schemas/brief.py`, `graph/nodes/outputs.py`

## 2. Agent behaviour (spec steps 1-6)

- [x] **S1 Intake:** role, location, optional seniority / work mode / currency stored in typed state.
- [x] **S2 Clarify:** ambiguous request -> 1-3 targeted questions -> resume at same point with answers in state.
      Clear request skips the pause. Vague answer -> at most one follow-up round, then proceed with stated assumptions.
- [x] **S3 Plan + gather:** search plan (title variants, location, date range, target count) -> tool calls -> dedupe.
      Too few postings -> broaden and retry (max 2) -> continue and **say so in the brief**.
- [x] **S4 Analyse:** demand & volume (count, recency, top employers); compensation (median, P25-P75, disclosure
      share, one currency + period); skills (counted once per posting, variants merged). Batch when > 200 postings.
- [x] **S5 Brief (JSON + Markdown):** summary (2-3 sentences), insights (each with confidence tag + posting count),
      recommendations (title, salary band, top skills), hiring outlook (exactly one + one-line reason),
      run notes (questions + answers, postings analysed, assumptions).
- [x] **S6 Edge cases, no crash / no garbage:**
  - [x] > 200 postings (batching)
  - [x] niche role / small location (few postings, honest low confidence)
  - [x] vague request **and** vague answer to a clarifying question (`tests/integration/test_edge_cases.py`)
  - [x] missing / inconsistent salary (hourly vs annual, none at all, Adzuna-predicted salaries)
  - [x] Adzuna rate limits (429), timeouts, 5xx, bad credentials, unsupported country (`test_edge_cases.py`, `test_adzuna_client.py`)

## 3. Good to have (RECOMMENDED)

- [x] **G1** Minimal web UI that handles the pause(s). FastAPI + React in `src/scout/api/`, `frontend/`
- [ ] **G2** Deployed app with a public link (Render, Docker) — Dockerfile is ready; public URL after you deploy
- [x] **G3** Second pause: user approves or edits the search plan before fetching. `graph/nodes/review_plan.py`
- [x] **G4** Parallel batch analysis with the `Send` API. `graph/routing.py::fan_out_batches`
- [x] **G5** Retries + fallback model on malformed LLM output. `src/scout/llm.py` (`tests/unit/test_llm_fallback.py`), plus template fallback per node

## 4. Stretch (BONUS)

- [x] **B1** Long-term memory: LangGraph `Store` remembers user preferences (currency, country, seniority) across runs. `graph/nodes/preferences.py`

## 5. Deliverables

- [ ] **D1** Public GitHub repo, clean structure, meaningful commits, no secrets, no assessment PDF
- [x] **D2** `README.md`: what it does, setup, how to run, known limitations
- [x] **D3** `.env.example`
- [x] **D4** `samples/01_clear_data_analyst_bangalore/` (brief.json, brief.md, transcript.md: no questions asked)
- [x] **D5** `samples/02_ambiguous_engineer_texas/` (brief.json, brief.md, transcript.md: shows questions + answers)
- [x] **D6** One-page write-up `docs/WRITEUP.md`: architecture, HITL, failure modes (honest), what's next
- [ ] **D7** 2-3 min demo walkthrough recording (Loom / unlisted YouTube) — script in `docs/DEMO_SCRIPT.md`

## 6. Rubric -> where we earn it

| Area | Weight | How we earn it |
|---|---|---|
| Graph architecture & state | 25% | Small single-purpose nodes; named router functions; reducers explained; graph diagram in README + UI |
| HITL & robustness | 20% | Interrupt-only nodes (no side effects); re-assess after answers; bounded loops; every failure recorded in state |
| Output quality | 20% | All numbers computed in code from postings; every insight carries `evidence_count` + posting IDs |
| Prompting & structured output | 15% | Strict JSON-schema structured output, field descriptions as instructions, retry + fallback model |
| Code quality & README | 10% | Typed, tested pure functions; one-command setup; honest limitations |
| Good to have & stretch | 5% | G1-G5 + B1, each fully integrated, not bolted on |
| Write-up | 5% | Clear reasoning; honest failure modes |

## 7. Live interview readiness

They will give a **new role + location on the spot**. The agent must handle any Adzuna-supported country,
resolve the country from the location, and degrade gracefully otherwise. Rehearse with 5+ unseen requests
(see `docs/IMPLEMENTATION_PLAN.md` Phase 6).
