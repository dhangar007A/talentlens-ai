# Architecture

This is the design target. Implementation may refine it; when it does, update this file and add an entry to
`docs/DECISIONS.md`.

## 1. Guiding principles

1. **One node = one responsibility.** LLM-calling nodes, interrupt nodes and deterministic compute nodes are separate.
2. **Routing is visible in the graph.** Two required decisions + the fetch loop are conditional edges with named routers.
3. **Numbers from code, words from the LLM.** The LLM extracts per-posting facts and writes prose; Python computes
   every statistic. Each insight carries `evidence_count` and sample `posting_ids`, so it traces back to postings.
4. **Bounded loops.** Clarify ≤ 2 rounds, broaden ≤ 2 retries, tool calls ≤ N per fetch attempt.
5. **Failures are data.** Errors become entries in `warnings` / `fetch_log` and end up in the brief's run notes.

## 2. Graph

```mermaid
flowchart TD
    START([START]) --> load_prefs[load_preferences<br/>Store read]
    load_prefs --> intake[intake<br/>LLM: parse + assess clarity]
    intake -->|route_after_intake| decide1{request clear?}
    decide1 -->|no, rounds < 2| clarify[[clarify<br/>interrupt: 1-3 questions]]
    decide1 -->|no role / unsupported country| reject[reject_request<br/>explain + stop]
    reject --> END
    clarify --> intake
    decide1 -->|yes / rounds used| plan[plan_search<br/>LLM: SearchPlan]
    plan -->|review enabled| review[[review_plan<br/>interrupt: approve / edit]]
    plan -->|review disabled| fetch_agent
    review --> fetch_agent[fetch_agent<br/>LLM + bind_tools]
    fetch_agent -->|route_fetch_loop: tool calls| tools[tools<br/>ToolNode: search_jobs]
    tools --> fetch_agent
    fetch_agent -->|route_fetch_loop: done / budget| collect[collect_postings<br/>normalise + dedupe]
    collect --> coverage{route_after_coverage<br/>enough postings?}
    coverage -->|too few, retries < 2| broaden[broaden_search<br/>widen plan]
    broaden --> fetch_agent
    coverage -->|enough / retries used / fatal API error| prep[prepare_analysis<br/>thin-data warning + baseline call]
    prep --> fan{fan_out_batches<br/>Send API}
    fan -->|Send x N| analyse[analyse_batch<br/>LLM: per-posting extraction]
    analyse --> merge[merge_analysis<br/>deterministic stats + evidence]
    merge --> brief[write_brief<br/>LLM: BriefDraft wording]
    brief --> finalize[finalize<br/>validate numbers + assemble MarketBrief + render MD]
    finalize --> END([END])
```

`[[ ]]` = pause for the user, `{ }` = agent decision. Zero postings is handled inside `fan_out_batches`
(routes straight to `merge_analysis`, which produces an explicit "insufficient data" brief).

## 3. State schema (`src/scout/state.py`)

`ScoutState` is a `TypedDict`; nested values are Pydantic models from `src/scout/schemas/`.
Reducers are explicit so concurrent writes (Send fan-out) and loops are well defined.

| Field | Type | Reducer | Written by | Why it exists |
|---|---|---|---|---|
| `raw_request` | `str` | overwrite | input | The user's original text, kept verbatim for run notes. |
| `request` | `HiringRequest \| None` | overwrite | intake | Parsed role, location, country_code, seniority, work_mode, currency. |
| `assessment` | `IntakeAssessment \| None` | overwrite | intake | `is_clear`, ambiguities, proposed questions, assumptions. Read by router #1. |
| `clarifications` | `list[ClarificationQA]` | append | clarify | Every question asked + answer given (run notes). |
| `clarify_rounds` | `int` | overwrite | clarify | Bounds the clarify loop (max 2). |
| `preferences` | `UserPreferences` | overwrite | load_preferences | Long-term memory from Store (currency, country, seniority). |
| `search_plan` | `SearchPlan \| None` | overwrite | plan_search, review_plan, broaden_search | Title variants, where, country, max_days_old, target_postings. |
| `search_adjustments` | `list[str]` | append | broaden_search | What each retry widened (location, window, titles). Run notes + fetch prompt. |
| `plan_review` | `PlanReview \| None` | overwrite | review_plan | Approved as-is or edited by the user (run notes). |
| `messages` | `list[AnyMessage]` | `add_messages` | fetch_agent, tools | Tool-calling conversation for the fetch loop only. |
| `fetch_attempt` | `int` | overwrite | broaden_search | 0 = first fetch, max 2 retries. Read by router #2. |
| `fetch_log` | `list[FetchRecord]` | append | collect_postings | Each API call: params, results, total count, error. Run-notes evidence. |
| `postings` | `list[Posting]` | custom `merge_postings` (dedupe by id + fuzzy key) | collect_postings | Normalised, deduplicated postings: the evidence base. |
| `market_baseline` | `MarketBaseline \| None` | overwrite | prepare_analysis | All-jobs count + mean salary for the final search location (outlook signals). |
| `batch_results` | `list[BatchResult]` | `operator.add` | analyse_batch (parallel) | Fan-in target for Send workers: extractions per batch, or the error if the batch failed. |
| `stats` | `MarketStats \| None` | overwrite | merge_analysis | All computed numbers: demand, salary, skills, outlook signals. |
| `evidence` | `BriefEvidence \| None` | overwrite | merge_analysis | What the brief may say: insight candidates (fact sentence, confidence + reason, posting ids, caveat), rule-based outlook, salary band, top titles/skills. |
| `brief_draft` | `BriefDraft \| None` | overwrite | write_brief | LLM wording only (summary, insight phrasing, title, lead skills, outlook reason). `None` if the LLM failed. |
| `brief` | `MarketBrief \| None` | overwrite | finalize | Final structured output: evidence + validated wording + run notes + cited sources. |
| `brief_markdown` | `str \| None` | overwrite | finalize | Rendered Markdown (deterministic, from `brief`). |
| `warnings` | `list[str]` | append | any node | Non-fatal issues surfaced in run notes. |

Per-run dependencies (settings, LLM factory, Adzuna client) are passed through the LangGraph **runtime context**
(`context_schema`), not state, so state stays serialisable and tests can inject fakes.

The checkpointer is built by `scout.checkpoint.make_checkpointer()`, which registers every Pydantic model stored in
state with the serializer (`allowed_msgpack_modules`). LangGraph refuses to restore unregistered classes, so **a new
model stored in state must be added to `STATE_MODEL_MODULES`**.

## 4. Nodes

| Node | Kind | Reads | Writes | Notes |
|---|---|---|---|---|
| `load_preferences` | Store | `runtime.store` | `preferences` | Namespace `("users", user_id, "preferences")`. Missing -> defaults. |
| `intake` | LLM (structured) | raw_request, clarifications, preferences | request, assessment | Rubric: ambiguous role family, ambiguous location scope, unsupported country. Deterministic post-checks override (e.g. country not in Adzuna list -> not clear). |
| `clarify` | **interrupt** | assessment | clarifications, clarify_rounds | `interrupt({"type": "clarification", "questions": [...]})`. Nothing before it has side effects. |
| `reject_request` | deterministic | request, warnings | brief_markdown, warnings | Ends cleanly when there is no role or no supported country after clarification. |
| `plan_search` | LLM (structured) | request | search_plan | 1-5 title variants, exclusions, `max_days_old=30`, `target_postings` (default 100). Clamped by `sanitise_plan`; the request decides the country. |
| `review_plan` | **interrupt** | search_plan | search_plan, plan_review | Enabled via context `review_plan=True`. Resume `{"action": "approve"}` or `{"action": "edit", "plan": {...}}` (validated with Pydantic). |
| `fetch_agent` | LLM + `bind_tools` | search_plan, messages | messages | Model chooses which variants / pages to call. Budget enforced by router. |
| `tools` | `ToolNode([search_jobs])` | messages | messages | Model chooses `query`, `pages` (1-5), `title_only`; location/country/date range come from `search_plan` via `ToolRuntime`. Title-relevance filter runs in the tool so the model sees relevant counts. `content_and_artifact`: compact summary for the model, postings as artifact. |
| `collect_postings` | deterministic | messages (artifacts) | postings, fetch_log, messages | Moves artifacts into state (reducer dedupes) and clears `messages` so each attempt starts fresh. Baseline call added in Phase 2. |
| `broaden_search` | LLM (structured) + deterministic ladder | search_plan, fetch_log, postings | search_plan, fetch_attempt, search_adjustments | LLM proposes the next-broader location (Leeds -> West Yorkshire -> England) and up to 3 new title variants; code sets the window (retry 1: 60 days, retry 2: 90) and filters variants. LLM failure -> drop the most specific part of "City, Region", else nationwide. |
| `prepare_analysis` | deterministic + 1 API call | postings, search_plan | market_baseline, warnings | Thin-data warning when below `MIN_POSTINGS`; all-jobs baseline for the final location (uses the request kept back by `BASELINE_RESERVE`). |
| `analyse_batch` | LLM (structured), **Send worker** | `BatchInput{batch, batch_index, request}` | batch_results | Per posting: `is_relevant`, `skills` (standard names), `seniority`, `work_mode`. Drops ids not in its batch. Failure -> `BatchResult.error`, never raises. |
| `merge_analysis` | deterministic | postings, batch_results, fetch_log, market_baseline | stats, evidence | Relevant = LLM says relevant, or not analysed (it passed the title filter). Calls `analysis/` demand, salary, skills, signals, then `build_evidence` (confidence + outlook rules). |
| `write_brief` | LLM (structured) | evidence, request, clarifications | brief_draft, warnings | Words the brief around the fact sentences. Prompt: copy numbers exactly, never change confidence or rating. Failure -> `brief_draft=None` + warning. |
| `finalize` | deterministic (+ Store in Phase 4) | evidence, brief_draft, postings, fetch_log, warnings | brief, brief_markdown, warnings | Any LLM sentence with a number not in the evidence is replaced by the code-written fact (warning recorded). Confidence, rating, band, signals always from evidence; lead skills restricted to real top skills. Adds run notes + cited source postings, renders Markdown (`render/markdown.py`). |

## 5. Routers (`src/scout/graph/routing.py`)

```python
def route_after_intake(state) -> Literal["clarify", "plan_search", "reject_request"]:
    # not clear AND has questions AND clarify_rounds < MAX_CLARIFY_ROUNDS -> "clarify"
    # no role or no supported country_code -> "reject_request", else "plan_search"

def route_after_plan(state, runtime) -> Literal["review_plan", "fetch_agent"]:
    # runtime.context.review_plan True -> "review_plan", else skip to fetch_agent

def route_fetch_loop(state) -> Literal["tools", "collect_postings"]:
    # last AI message has tool_calls AND tool-call budget left -> "tools"

def route_after_coverage(state) -> Literal["broaden_search", "prepare_analysis"]:
    # postings < MIN_POSTINGS AND fetch_attempt < MAX_FETCH_RETRIES
    #   AND no fatal fetch error (auth, budget, 429 or 5xx after client retries) -> "broaden_search"

def fan_out_batches(state) -> list[Send] | Literal["merge_analysis"]:   # edge from prepare_analysis
    # [Send("analyse_batch", {"batch": b, "batch_index": i, "request": ...}) for each batch]
    # no postings -> "merge_analysis" directly
```

Constants live in `src/scout/config.py`: `MAX_CLARIFY_ROUNDS=2`, `MAX_FETCH_RETRIES=2`, `MIN_POSTINGS=25`,
`BATCH_SIZE=50`, `MAX_TOOL_CALLS_PER_ATTEMPT=6`, `BASELINE_RESERVE=1`.

## 6. Human-in-the-loop mechanics

- Both pauses use `langgraph.types.interrupt(payload)`. The run returns with `__interrupt__` in the result; the
  API/CLI shows `payload` to the user.
- Resume: `graph.invoke(Command(resume=answer), config={"configurable": {"thread_id": tid}})` on the **same
  thread_id**. The checkpointer restores state and **re-runs the interrupted node from its first line**;
  `interrupt()` then returns `answer` instead of pausing.
- Therefore interrupt nodes contain **no LLM calls and no I/O before `interrupt()`**. Questions are generated by
  `intake` and stored in state; `clarify` only displays them.
- After clarification the graph goes **back to `intake`**, which re-assesses with the answers. That is how a vague
  answer ("idk, anywhere") is caught. After `MAX_CLARIFY_ROUNDS` it proceeds and records explicit assumptions.

Interrupt payload contract (shared by CLI, API and frontend):

```json
{"type": "clarification", "round": 1, "questions": [{"id": "q1", "question": "...", "options": ["...", "..."]}]}
{"type": "plan_review", "plan": { "...SearchPlan..." }}
```

Resume values:

```json
{"answers": {"q1": "Software engineer", "q2": "Austin only"}}
{"action": "approve"}  |  {"action": "edit", "plan": { "...partial SearchPlan..." }}
```

## 7. Key schemas (`src/scout/schemas/`)

- `HiringRequest`: role, location, country_code (Adzuna list), seniority?, work_mode?, currency?
- `IntakeAssessment`: is_clear, ambiguities[], questions[1..3], assumptions[]
- `SearchPlan`: title_variants[1..5], exclude_terms[], where, country_code, max_days_old, target_postings, title_only
- `Posting`: id, title, company, location, created, description, salary_min/max, salary_is_predicted, contract_time, url
- `PostingExtraction`: posting_id, is_relevant, skills[], seniority?, work_mode?
- `MarketStats`: demand (relevant_count, total_market_count, recency buckets, top_employers), salary (n_disclosed,
  disclosure_share, median, p25, p75, currency, period="annual", excluded_predicted), skills (top N with count +
  share), outlook_signals, data_quality notes
- `BriefEvidence` (code): candidates[InsightCandidate], outlook(OutlookAssessment), top_titles, top_skills, salary_band?
- `BriefDraft` (LLM): summary, insights[{id, finding}], recommended_title, title_rationale, lead_skills,
  skills_rationale, outlook_reason
- `MarketBrief`: role, location, country_code, date_window_days, generated_at, summary, insights[Insight],
  recommendations(Recommendations), hiring_outlook(HiringOutlook), run_notes(RunNotes), sources[SourcePosting]
  - `Insight`: id, dimension (demand | compensation | skills), finding, confidence (High | Medium | Low),
    confidence_reason, evidence_count, posting_ids (sample), caveat?
  - `Recommendations`: job_title + rationale, salary_band? + guidance, lead_skills + rationale
  - `HiringOutlook`: rating (Favourable | Competitive | Hard to fill), reason (one line), confidence, signals
  - `RunNotes`: request, questions_asked, postings_fetched/analysed, searches, search_adjustments, assumptions,
    data_notes, warnings

Every schema field gets a `Field(description=...)`; these descriptions are part of the prompt.

## 8. Analysis rules (deterministic, `src/scout/analysis/`)

- **Salary:** per posting midpoint of min/max; drop `salary_is_predicted=1`; normalise period with per-currency
  magnitude thresholds (hourly x 2080, daily x 260, monthly x 12) and record every conversion; drop IQR outliers;
  report median + P25-P75 annual in one currency. Fewer than 5 disclosed salaries -> no band, Low confidence.
- **Skills:** alias map (`postgres` / `postgresql` -> `PostgreSQL`) + case/punctuation normalisation + LLM canonical
  names; `set()` per posting so each posting counts a skill once; report count and share of analysed postings.
- **Demand:** relevant count, Adzuna total count, share posted in ≤ 7 / ≤ 30 days, top 5 employers by postings.
- **Confidence (`analysis/confidence.py`, DECISIONS D9):** High ≥ 30 supporting postings; Medium 10-29; Low < 10.
  Salary uses the disclosed-salary count (High ≥ 20, Medium 8-19, Low < 8) and drops one level when the middle
  50% is wider than 60% of the median. Skills are capped at Medium (snippets); the Adzuna pay-premium insight is
  capped at Medium (includes estimates). Each insight stores the reason for its level.
- **Hiring outlook (`analysis/outlook.py`, D10):** five signals score +1 / 0 / -1 (demand share of all local ads,
  share posted in 7 days, pay premium, senior share, volume). Score ≥ 3 Hard to fill, 1-2 Competitive, ≤ 0
  Favourable; < 10 postings -> Competitive with Low confidence. The rule picks the rating; the LLM only phrases
  the one-line reason.
- **Number validation (`analysis/validation.py`, D21):** every number in LLM wording must appear in the evidence
  text; otherwise `finalize` uses the code-written sentence.

## 9. LLM layer (`src/scout/llm.py`)

- `ChatOpenAI(model=OPENAI_MODEL, temperature=0)`; structured output via `with_structured_output(Model, method="json_schema", strict=True)` (verify args against installed version).
- `.with_retry(stop_after_attempt=2)` then `.with_fallbacks([fallback_model_structured])` (`OPENAI_FALLBACK_MODEL`).
- Final safety net per node: on total failure, record a warning and use a deterministic fallback (e.g. brief
  assembled purely from stats with template sentences) so the run never crashes.

## 10. API (`src/scout/api/`)

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/runs` | `{request, user_id, review_plan}` | `RunResponse` |
| POST | `/api/runs/{thread_id}/resume` | `{resume: <resume value>}` | `RunResponse` |
| GET | `/api/runs/{thread_id}` | | current status + progress + brief if done |
| GET | `/api/runs/{thread_id}/brief.pdf` | | PDF of the completed brief |
| GET | `/api/runs/{thread_id}/events` | | SSE stream of node updates (Phase 4 polish) |
| GET | `/api/graph` | | Mermaid source of the compiled graph |
| GET/PUT | `/api/preferences/{user_id}` | | Store-backed preferences |
| GET | `/api/health` | | ok |

`RunResponse = {thread_id, status: "running" | "interrupted" | "completed" | "failed", interrupt?: payload, brief?: MarketBrief, brief_markdown?: str, progress: [node names], error?: str}`.
Mutating `/api` routes require header `X-Demo-Code` when `DEMO_ACCESS_CODE` is set. New runs are capped at `MAX_RUNS_PER_IP_PER_DAY` (8).
The compiled graph + `InMemorySaver` + `InMemoryStore` are module-level singletons (single process). The built
frontend is served as static files by FastAPI so one container serves everything.

## 11. Repository layout

```
├── AGENTS.md  README.md  .env.example  .gitignore  pyproject.toml  langgraph.json  Dockerfile
├── docs/            SPEC, ARCHITECTURE, IMPLEMENTATION_PLAN, DECISIONS, ADZUNA_API, SETUP, WRITEUP
├── src/scout/
│   ├── config.py  llm.py  state.py  cli.py
│   ├── schemas/     request.py plan.py posting.py analysis.py brief.py preferences.py
│   ├── tools/       adzuna_client.py jobs_tool.py
│   ├── analysis/    salary.py skills.py demand.py confidence.py outlook.py
│   ├── prompts/     intake.py plan.py fetch.py analyse.py brief.py
│   ├── graph/       builder.py routing.py nodes/*.py
│   ├── render/      markdown.py
│   └── api/         main.py routes.py models.py
├── tests/           unit/ integration/ fixtures/
├── samples/         01_clear_data_analyst_bangalore/ 02_ambiguous_engineer_texas/
└── frontend/        Vite + React + TS
```
