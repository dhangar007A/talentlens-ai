# Talent Market Scout — design write-up

The agent is a hand-built LangGraph `StateGraph`, not a prebuilt ReAct loop. That is the whole architectural bet: the assessment scores **visible state, named routing, and human-in-the-loop pauses**. Each node does one kind of work (LLM, interrupt, or deterministic compute). Two required decisions sit on conditional edges — `route_after_intake` (clear enough to search?) and `route_after_coverage` (enough postings, or broaden at most twice?). A third, optional edge (`route_after_plan`) pauses for plan approval when the UI asks for it.

**State** is a `TypedDict` of Pydantic models. Reducers are explicit: lists that accumulate (`clarifications`, `fetch_log`, `warnings`) use `operator.add`; postings use a custom merge that dedupes Adzuna ids and collapsed multi-city reposts; the fetch-loop `messages` use `add_messages` and are wiped after each attempt so retries start clean. Dependencies (OpenAI, Adzuna) travel in `ScoutContext`, not state, so checkpoints stay serialisable and tests inject fakes.

**Numbers come from code.** The LLM extracts per-posting facts (relevance, skills, seniority) and later rewords insight sentences. Counts, medians, percentiles, disclosure share, skill shares and the hiring-outlook *rating* are computed in `src/scout/analysis/`. `finalize` rejects any LLM sentence that contains a number not present in those facts and falls back to the template sentence. That is how “every number traces back to real postings” is a guarantee rather than a prompt hope.

## Human-in-the-loop

`clarify` and `review_plan` call `interrupt()` and **nothing else before it**. LangGraph re-runs an interrupted node from the top on `Command(resume=...)`; any LLM call in that node would fire twice and could change the questions. Intake therefore *writes* the questions into state; clarify only displays them. After answers, the graph loops **back to intake**, which re-assesses. A vague “not sure” is caught for one more round (`MAX_CLARIFY_ROUNDS=2`), then the agent proceeds with stated assumptions rather than hanging. Resume uses the same `thread_id` and the in-memory checkpointer.

## Failure modes (honest)

- **Adzuna descriptions are ~500 characters.** Skill shares are lower bounds (often 5–10% for the top skill). The brief prints that caveat and caps skills confidence at Medium.
- **India pay disclosure is thin** (~10% of ads). Bangalore Data Analyst briefs often rest on five disclosed salaries; that band is Low confidence. The US mix is the opposite: most Adzuna salaries are *predicted*, so we exclude them from the band and still get a usable disclosed sample in large markets.
- **Outlook is demand-side only.** Job ads are not talent supply. Five transparent signals (demand share of all local ads, recency, pay premium, senior mix, volume) score +1/0/−1. The LLM may only phrase the reason; it cannot change the rating. Thresholds are judgement calls.
- **Title matching is crude.** Word-prefix filters stop “Programmer” pulling in “Statistical Programmer”, but “data” still matches “database”. LLM relevance in `analyse_batch` is the second filter; unanalysed postings (failed batches) still count toward volume (they already passed the title filter).
- **Persistence is in-memory.** Checkpoints and the preferences Store reset when the process sleeps. Fine for a demo; not a production memory.
- **429 / 5xx after three client retries stop broadening.** Retrying a wider geography would hit the same wall and waste quota. The brief then says so.

What we would do next: a Postgres checkpointer/store, licensed full job descriptions, a supply-side signal, a golden-brief eval set, and streaming the UI off node updates.
