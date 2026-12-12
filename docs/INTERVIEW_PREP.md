# Interview prep

Short answers grounded in this repo. Point at the file if they ask to walk the code.

**Why TypedDict + reducers, not a Pydantic state class?**  
LangGraph reducers (`operator.add`, `add_messages`, `merge_postings`) are how fan-in and loops merge writes. A TypedDict with `Annotated[..., reducer]` is the supported pattern. Nested *values* are still Pydantic (`HiringRequest`, `MarketBrief`) so we get validation and `model_dump_json`.

**What happens on resume?**  
`interrupt()` raises a special signal; the checkpointer saves state with `next=("clarify",)`. `Command(resume=...)` on the **same `thread_id`** re-enters `clarify` from line 1. `interrupt()` then *returns* the resume value instead of pausing. That is why there is no I/O before it (`graph/nodes/clarify.py`).

**Why loop back to intake instead of parsing answers in clarify?**  
A vague answer must be noticed. Intake is the only node that knows the rubric. After two rounds it is forced to proceed (`MAX_CLARIFY_ROUNDS`) and record assumptions.

**How does Send fan-in work?**  
`fan_out_batches` returns `list[Send("analyse_batch", {batch, batch_index, request})]`. Each worker writes `batch_results` with `operator.add`. `analyse_batch` edges to `merge_analysis`, which runs once all workers finish. Zero postings skips Send and routes straight to merge.

**How is confidence set?**  
`analysis/confidence.py`: High ≥ 30 postings / 20 disclosed salaries; Medium 10–29 / 8–19; else Low. Wide salary spread (IQR/median > 0.6) drops one level. Skills and the Adzuna pay-premium insight are capped at Medium. The LLM cannot change the tag.

**How is outlook decided?**  
`analysis/outlook.py`, D10. Five signals, score ≥ 3 Hard to fill, 1–2 Competitive, ≤ 0 Favourable. < 10 postings → Competitive + Low as a neutral default.

**Unseen country?**  
`apply_guards` nulls `country_code` if it is not in `ADZUNA_COUNTRIES`. Router #1 goes to `reject_request` after clarify rounds. Dubai is a tested path.

**What if Adzuna is down?**  
Client retries 429/5xx three times, then records `AdzunaUpstreamError` on the fetch record. Coverage treats it as fatal (D26). Brief still renders, Low confidence, error in run notes.

**What if the LLM returns garbage JSON?**  
`with_structured_output(..., strict=True)` → retry → fallback model. Node `except` still fires: intake rejects, plan uses `default_plan`, analyse records `BatchResult.error`, write_brief uses template sentences. Tests: `test_llm_fallback.py`, `test_edge_cases.py`.

**Cost per run?**  
A Bangalore run is a handful of Adzuna pages (cached in dev) plus ~3–6 cheap OpenAI calls (intake, plan, tool loop, 1–5 analysis batches, brief). Cents, not dollars, with `gpt-4.1-mini`. Live Adzuna budget is 15 requests/run including one reserved for the all-jobs baseline.

**Scale beyond in-memory?**  
Swap `InMemorySaver` / `InMemoryStore` for Postgres (LangGraph has both). The rest of the graph does not change because state is already serialisable via `allowed_msgpack_modules`.
