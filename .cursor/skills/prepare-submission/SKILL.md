---
name: prepare-submission
description: Prepares the Joveo assessment deliverables for the Talent Market Scout Agent (README, one-page write-up, demo walkthrough script, interview prep, final repo checks). Use in the final phase or when the user asks for the README, write-up, demo script, or submission checklist.
disable-model-invocation: true
---

# Prepare the submission

## 1. README.md (root)
Sections, in order:
1. One-paragraph what it does + screenshot/GIF of the UI
2. Graph diagram (Mermaid from `build_graph().get_graph().draw_mermaid()`)
3. Quick start: keys -> `.env` -> `uv sync` -> CLI run -> API + UI run (copy-pasteable, tested from a fresh clone)
4. How it works: state, nodes, the two routing decisions, the pauses (link `docs/ARCHITECTURE.md`)
5. Output: brief fields, confidence thresholds, outlook rule (link samples)
6. Edge cases handled (table)
7. Known limitations (honest: truncated descriptions, demand-only outlook, Adzuna coverage, in-memory persistence, heuristic thresholds)
8. Live demo link, write-up link, video link

## 2. docs/WRITEUP.md (one page, around 600 words)
- **Architecture:** graph + state, why one-responsibility nodes, numbers-in-code principle
- **Human-in-the-loop:** where it pauses (clarify, plan review), interrupt/Command/checkpointer mechanics,
  re-assessment loop for vague answers
- **Failure modes (honest):** pull from `docs/DECISIONS.md` trade-offs and rehearsal failures; e.g. skill
  extraction on 500-char snippets, salary-period heuristics misclassifying edge values, outlook lacks supply data,
  title relevance filter false positives
- **What's next:** persistent checkpointer/store, full JD text via licensed source, supply-side data,
  eval set with golden briefs, caching + cost controls, streaming UI

## 3. Demo walkthrough script (2-3 min)
1. 0:00 Problem + output in one sentence; show a finished brief
2. 0:20 Graph in LangGraph Studio or `/api/graph`: point at both decisions + both pauses
3. 0:50 `state.py`: 3-4 key fields and their reducers
4. 1:15 Live run "Engineer, Texas": pause, answer, plan review, brief
5. 2:00 Design choices: numbers in code, interrupt-only nodes, Send batching, retries/fallback
6. 2:40 One honest limitation + what's next

## 4. Interview prep
Generate `docs/INTERVIEW_PREP.md` with likely questions and concise answers grounded in this codebase:
why TypedDict + reducers, what happens on resume, why loop back to intake, how Send fan-in works, how confidence
is set, what breaks for an unseen country, cost per run, how to scale beyond in-memory.

## 5. Final checks
- [ ] All `docs/SPEC.md` items ticked or listed as limitations
- [ ] Fresh clone in a temp dir -> follow README -> works
- [ ] No secrets in history, assessment PDF not committed, repo public
- [ ] Samples regenerated after the last code change
- [ ] Links to repo, write-up, video (and live app) collected for the submission email
