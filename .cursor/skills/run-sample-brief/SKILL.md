---
name: run-sample-brief
description: Runs the Talent Market Scout Agent on a hiring request and saves the brief (JSON + Markdown) and a transcript of questions and answers into samples/. Use when generating the required sample runs, refreshing samples after changes, or rehearsing a live-interview request.
disable-model-invocation: true
---

# Run and save a sample brief

## Required samples (assessment deliverable)
| Folder | Request | Expected |
|---|---|---|
| `samples/01_clear_data_analyst_bangalore/` | `Data Analyst, Bangalore` | Goes straight through, no questions |
| `samples/02_ambiguous_engineer_texas/` | `Engineer, Texas` | Clarifying pause with 1-3 questions, then brief |

## Steps
1. Ensure live data: set `ADZUNA_CACHE=0` for final samples (cached data may be stale).
2. Run with the save flag (plan review off for the clear sample so it goes straight through):
   ```powershell
   uv run python -m scout.cli "Data Analyst, Bangalore" --save samples/01_clear_data_analyst_bangalore
   uv run python -m scout.cli "Engineer, Texas" --save samples/02_ambiguous_engineer_texas
   ```
   For the ambiguous run, answer like a real CSM would (e.g. "Software engineer", "Austin and Dallas", "Mid-level").
3. The folder must contain:
   - `brief.json`: `MarketBrief` JSON
   - `brief.md`: rendered Markdown
   - `transcript.md`: the request, every interrupt payload, every answer given, node sequence, warnings, timestamp
4. Quality check before committing (fix the agent, not the sample, if any fail):
   - [ ] Summary is 2-3 sentences and specific to role + location
   - [ ] Every insight has confidence + evidence_count; numbers match `stats`
   - [ ] Salary band states currency and period; disclosure share present
   - [ ] Skills show no duplicates or variant spellings
   - [ ] Exactly one hiring outlook with a one-line reason
   - [ ] Run notes list questions/answers, postings analysed, assumptions, retries
5. Never hand-edit generated sample files. Regenerate instead.

## Rehearsal mode (interview prep)
Run 5 unseen requests across countries without saving, e.g. `Nurse, Manchester`, `DevOps Engineer, Berlin`,
`Accountant, Sydney`, `Sales, Mumbai`, `ML Engineer, Remote US`. Note every failure in `docs/DECISIONS.md` or as a
fix task.
