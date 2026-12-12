# Design Decisions Log

Short ADR-style entries. Append a new entry whenever a non-obvious choice is made; these feed the write-up and
the interview. Format: context, decision, why, trade-off.

## D1: Python + LangGraph StateGraph, explicit graph (no prebuilt agent)
- **Decision:** Hand-built `StateGraph`; `ToolNode` allowed for the tool loop, but no `create_react_agent` /
  `create_agent` for the overall flow.
- **Why:** The rubric scores visible state, nodes and routing decisions (25%). A prebuilt agent hides them.
- **Trade-off:** More code to write and explain.

## D2: OpenAI as the LLM, configurable model names
- **Decision:** `langchain-openai`; `OPENAI_MODEL` (default a small, cheap model) and `OPENAI_FALLBACK_MODEL` in `.env`.
- **Why:** Reliable strict JSON-schema structured output, low cost per run (cents).
- **Trade-off:** Vendor lock-in for the strict-schema feature; mitigated by keeping the LLM factory in one file.

## D3: Numbers are computed in code, never by the LLM
- **Decision:** LLM extracts per-posting facts (relevance, skills) and writes prose; `analysis/` computes every
  statistic; `finalize` overwrites numeric fields in the brief from `stats`.
- **Why:** "Every number traces back to real postings" (Output quality, 20%). LLMs miscount and hallucinate.
- **Trade-off:** Two-step design (extract -> compute -> narrate) costs one more LLM call.

## D4: Separate `intake` (LLM) and `clarify` (interrupt-only) nodes; loop back to intake
- **Why:** An interrupted node re-runs from the top on resume; putting the LLM call in the same node would re-call
  the LLM (cost + possibly different questions). Looping back lets the agent catch vague answers.
- **Trade-off:** One extra LLM call per clarify round. Bounded by `MAX_CLARIFY_ROUNDS=2`.

## D5: Tool returns `content_and_artifact`
- **Why:** The model only needs a compact summary (count, sample titles) to decide its next call; full postings go
  to state via the artifact. This keeps the tool loop's context small even with 250 postings.

## D6: Dedupe by Adzuna id, then normalised (title, company); keep the list of cities
- **Why:** Adzuna aggregates many boards, and the spike showed one requisition posted once per city
  (21 of 50 "software engineer, Texas" results were such repeats). Counting each copy would let one employer
  dominate skill shares and salary percentiles.
- **Trade-off:** Two genuinely separate openings with identical titles at one company collapse into one. The
  collapsed count and city list are kept so demand insights can still mention them.

## D7: Batch analysis with Send, fixed batch size (~50), always batching
- **Why:** The spec requires batching above 200; always batching keeps one code path and makes parallelism the
  default. Adzuna descriptions are ~500-char snippets, so 50 postings is ~8-10k tokens, well within context.

## D8: Exclude Adzuna-predicted salaries from disclosed pay
- **Why:** `salary_is_predicted=1` is Adzuna's model estimate, not employer evidence. Counting it would inflate the
  disclosure share and blur the band.

## D9: Confidence thresholds (initial, tune after Phase 2 data)
- High ≥ 30 supporting postings + consistent signal; Medium 10-29 or mixed; Low < 10.
  Salary: High ≥ 20 disclosed, Medium 8-19, Low < 8.
- **Why:** Below ~10 a single employer can dominate; ≥ 30 gives stable medians and skill shares.
  _Update with evidence from real runs._

## D10: Rule-based hiring outlook, LLM phrases the reason
- **Why:** Job ads measure demand, not talent supply, so any outlook is a heuristic. Making it a transparent rule
  (demand share vs local baseline, recency, pay premium, niche-skill share) is explainable and honest.
- **Trade-off:** Thresholds are judgement calls; documented as a limitation.

## D11: FastAPI + React frontend served from one container; Render deployment
- **Why:** A custom UI makes the two pauses explicit; one container keeps deployment simple.
- **Trade-off:** `InMemorySaver`/`InMemoryStore` reset on restart/sleep (free tier). Acceptable for a demo; a
  persistent checkpointer/store is listed under "What's next".

## D13: Pay premium compares Adzuna `mean` with Adzuna `mean`
- **Decision:** For the outlook signal, pay premium = role-query `mean` / all-jobs `mean` for the same location and
  date window. The brief's salary band still uses disclosed salaries only (D8).
- **Why:** Both means include Adzuna-predicted salaries, so the ratio is like for like. Comparing our disclosed-only
  median with an all-jobs mean that includes predictions would mix two different populations.

## D14: Explicit `reject_request` exit instead of guessing a country
- **Decision:** Router #1 has a third branch. With no role, or a location outside Adzuna's 19 countries after the
  clarify rounds are used, the run ends with an explanation rather than searching a guessed country.
- **Why:** Searching the wrong country would produce a confident-looking brief about the wrong market ("garbage").

## D15: Title-relevance filter runs inside the tool; the model picks queries, the plan pins location
- **Decision:** `search_jobs` takes only `query`, `pages`, `title_only`. Location, country, date range and
  exclusions come from `search_plan` through `ToolRuntime`. Postings whose title does not contain every word of the
  query or a planned variant are dropped before the model sees the counts.
- **Why:** The model genuinely decides how to search (which variants, how deep) but cannot drift to another
  market, and it sees "64 fetched, 12 relevant" so it can change strategy. Phase 1 runs showed a bare "Programmer"
  variant pulling in "Statistical Programmer", so the plan prompt now forbids single generic words.
- **Trade-off:** Word-prefix matching is crude ("data" matches "database"); the LLM relevance check in batch
  analysis (Phase 2) is the second filter.

## D16: Broadening = LLM picks the wider location, code picks everything else
- **Decision:** `broaden_search` asks the LLM for the next-broader location and up to 3 new titles; code fixes the
  date window ladder (60 then 90 days), rejects single-word or duplicate titles, and falls back to "drop the most
  specific part of the location" if the LLM fails. Retries stop early on auth errors or an exhausted budget.
- **Why:** Knowing that Leeds sits in West Yorkshire needs world knowledge; the rest should be predictable.
  The live "Underwater Welder, Leeds" run went Leeds -> West Yorkshire -> England and ended with an honest
  "0 postings, directional only" warning instead of crashing.

## D17: Request budget with a reserve and in-run memo
- **Decision:** 15 Adzuna requests per run; the fetch loop leaves 1 for the baseline call; identical requests
  in one run are served from memory.
- **Why:** The first niche run spent its 12-request budget repeating dead searches on each retry and lost the
  baseline. The free tier allows ~250 requests/day, so waste matters.

## D18: Skills are filtered in code as well as in the prompt
- **Decision:** `compute_skills` drops a small list of generic topics ("data analysis", "analytics",
  "software development", "cloud") and the role's own name, on top of the prompt instruction.
- **Why:** Live runs showed the model still returning "data science" and "analytics" for Data Analysts.
  Skill shares remain low (top skill 10-15%) because descriptions are 500-char snippets. The brief must present
  them as lower bounds.

## D19: Postings the LLM did not analyse still count
- **Decision:** In `merge_analysis`, a posting is relevant if the LLM said so **or** it has no extraction (failed
  batch / dropped id). Such postings count toward volume and pay but not skills, and a data note says so.
- **Why:** They already passed the title filter; dropping them would make a transient LLM failure shrink the
  market. Spec: "graceful handling of failures".

## D12: Dependencies via LangGraph runtime context, not state
- **Why:** State must stay serialisable for the checkpointer; injecting the LLM/client lets tests run offline.
