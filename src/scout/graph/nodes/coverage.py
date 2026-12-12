"""broaden_search (decision #2's "too few" branch) and prepare_analysis (the "continue" branch)."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from scout.config import MIN_POSTINGS
from scout.context import ScoutContext, resolve_context
from scout.prompts import broaden as prompt
from scout.schemas import BroadenedSearch, SearchPlan
from scout.schemas.analysis import MarketBaseline
from scout.state import ScoutState
from scout.tools.adzuna_client import AdzunaError

logger = logging.getLogger(__name__)

# Date window per retry: attempt 1 -> 60 days, attempt 2 -> 90 days.
DAYS_BY_ATTEMPT = {1: 60, 2: 90}
MAX_TITLE_VARIANTS = 8


def broaden_search(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    """Widen location, date window and title variants by one step, then fetch again."""
    ctx = resolve_context(runtime.context)
    plan = state["search_plan"]
    attempt = state.get("fetch_attempt", 0) + 1
    relevant = len(state.get("postings", []))

    try:
        change: BroadenedSearch = ctx.llm.structured(BroadenedSearch).invoke(
            [
                SystemMessage(prompt.SYSTEM),
                HumanMessage(prompt.build_user_message(plan, state.get("fetch_log", []), relevant)),
            ]
        )
    except Exception as e:
        logger.exception("broaden_search LLM call failed")
        change = default_broadening(plan)
        change.rationale += f" (LLM unavailable: {type(e).__name__})"

    new_plan = apply_broadening(plan, change, attempt)
    changes = []
    if new_plan.where != plan.where:
        changes.append(
            f"location '{plan.where or 'nationwide'}' -> '{new_plan.where or 'nationwide'}'"
        )
    if new_plan.max_days_old != plan.max_days_old:
        changes.append(f"window {plan.max_days_old} -> {new_plan.max_days_old} days")
    added = [v for v in new_plan.title_variants if v not in plan.title_variants]
    if added:
        changes.append(f"added titles {added}")
    note = (
        f"Retry {attempt}: only {relevant} relevant postings, so broadened "
        f"{'; '.join(changes) or 'the search (no further widening possible)'}"
    )
    return {"search_plan": new_plan, "fetch_attempt": attempt, "search_adjustments": [note]}


def default_broadening(plan: SearchPlan) -> BroadenedSearch:
    """Deterministic fallback: drop the most specific part of 'City, Region', else go nationwide."""
    parts = [p.strip() for p in plan.where.split(",") if p.strip()]
    where = ", ".join(parts[1:]) if len(parts) > 1 else ""
    return BroadenedSearch(where=where, extra_title_variants=[], rationale="Default widening.")


def apply_broadening(plan: SearchPlan, change: BroadenedSearch, attempt: int) -> SearchPlan:
    variants = list(plan.title_variants)
    for v in change.extra_title_variants:
        v = v.strip()
        if v and len(v.split()) >= 2 and v.lower() not in {x.lower() for x in variants}:
            variants.append(v)
    return plan.model_copy(
        update={
            "where": change.where.strip(),
            "title_variants": variants[:MAX_TITLE_VARIANTS],
            "max_days_old": max(plan.max_days_old, DAYS_BY_ATTEMPT.get(attempt, 90)),
        }
    )


def prepare_analysis(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    """Record thin-data warnings and fetch the all-jobs baseline for the final search location."""
    ctx = resolve_context(runtime.context)
    plan = state["search_plan"]
    found = len(state.get("postings", []))
    warnings: list[str] = []
    if found < MIN_POSTINGS:
        warnings.append(
            f"Only {found} relevant postings after {state.get('fetch_attempt', 0)} broadened "
            f"search(es) (minimum for solid findings: {MIN_POSTINGS}); treat findings as directional."
        )

    baseline = None
    try:
        page = ctx.adzuna.search(
            plan.country_code,
            where=plan.where or None,
            max_days_old=plan.max_days_old,
            results_per_page=1,
        )
        baseline = MarketBaseline(
            where=plan.where,
            max_days_old=plan.max_days_old,
            total_count=page.total_count,
            mean_salary=page.mean_salary,
        )
    except AdzunaError as e:
        warnings.append(
            f"Market baseline unavailable ({type(e).__name__}); outlook uses fewer signals."
        )
    return {"market_baseline": baseline, "warnings": warnings}
