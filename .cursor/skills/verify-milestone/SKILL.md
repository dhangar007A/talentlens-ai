---
name: verify-milestone
description: Verifies a completed implementation phase of the Talent Market Scout Agent (lint, tests, live smoke runs, spec checklist, secret scan) and proposes a commit. Use at the end of each phase in docs/IMPLEMENTATION_PLAN.md or when the user says "verify", "check phase", or "ready to commit".
disable-model-invocation: true
---

# Verify a milestone

Run every step; report results as a short pass/fail table. Do not tick SPEC items that failed.

## 1. Static checks
```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```
Fix failures before continuing.

## 2. Graph sanity
```powershell
uv run python -c "from scout.graph.builder import build_graph; print(build_graph().get_graph().draw_mermaid())"
```
Compare against `docs/ARCHITECTURE.md` §2. Any difference -> update the doc or the code.

## 3. Live smoke runs (uses API quota; keep ADZUNA_CACHE=1)
Run what the phase enables:
```powershell
uv run python -m scout.cli "Data Analyst, Bangalore"          # expect: no clarification
uv run python -m scout.cli "Engineer, Texas"                   # expect: clarification pause, then resume
```
Check: the pause shows 1-3 questions, the resume continues on the same thread, no tracebacks, and warnings appear in run notes.
From Phase 3 on, also inspect the brief: every number in the Markdown exists in `stats`, every insight has
confidence + evidence_count, and there is exactly one outlook.

## 4. Edge cases (Phase 5+)
Walk `docs/SPEC.md` S6 and run or test each item.

## 5. Spec + docs
- Tick newly proven items in `docs/SPEC.md` (IDs like M2, S4, G3).
- Confirm `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` match the code.
- New env vars present in `.env.example`.

## 6. Secret and hygiene scan
```powershell
git status --short
git diff --cached --name-only | Select-String -Pattern "\.env$|\.pdf$|\.cache"
git grep -n -I -E "sk-[A-Za-z0-9]{20,}|ADZUNA_APP_KEY=[^ ]+" -- . ":!.env.example"
```
All three must show nothing suspicious. The assessment PDF must never be staged.

## 7. Commit
Propose Conventional Commit message(s), one per logical change, e.g.
`feat(graph): add clarify interrupt and resume via Command`
`test(analysis): cover hourly and predicted salary normalisation`
Ask the user before committing or pushing.
