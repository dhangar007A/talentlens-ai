# Demo walkthrough (2–3 min)

1. **0:00 — Problem.** “A CSM types a hiring request; we return an evidence-backed talent market brief from live Adzuna ads. Numbers are computed in code; the LLM only writes wording.” Show `samples/01_clear_data_analyst_bangalore/brief.md` (or a finished UI brief).
2. **0:20 — Graph.** Open `/api/graph` or LangGraph Studio. Point at `route_after_intake` (clarify vs skip vs reject), `route_after_coverage` (broaden ≤ 2), the two `[[interrupt]]` nodes, and Send into `analyse_batch`.
3. **0:50 — State.** `src/scout/state.py`: `clarifications` append, `postings` custom merge, `messages` cleared after fetch, `evidence` vs `brief_draft` vs `brief`.
4. **1:15 — Live HITL.** UI: “Engineer, Texas” + plan-review checkbox. Answer Software Engineer / Austin. Approve the plan. Land on Hard-to-fill Austin brief with $169k median.
5. **2:00 — Design.** Numbers in `analysis/`; `finalize` number-validator; interrupt-only nodes; Send batches of 50; OpenAI retry + fallback model.
6. **2:40 — Honest limit.** Skill shares are lower bounds because Adzuna snippets are 500 characters. Next: persistent store, full JDs, supply-side data.
