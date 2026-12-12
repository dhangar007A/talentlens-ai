"""plan_search: draft the search plan (title variants, location, date range, target count)."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from scout.context import ScoutContext, resolve_context
from scout.prompts import plan as prompt
from scout.schemas import HiringRequest, SearchPlan
from scout.state import ScoutState

logger = logging.getLogger(__name__)


def plan_search(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    ctx = resolve_context(runtime.context)
    request = state["request"]
    messages = [
        SystemMessage(prompt.SYSTEM),
        HumanMessage(prompt.build_user_message(request, state.get("clarifications", []))),
    ]
    warnings: list[str] = []
    try:
        plan: SearchPlan = ctx.llm.structured(SearchPlan).invoke(messages)
    except Exception as e:
        logger.exception("plan_search LLM call failed")
        plan = default_plan(request)
        warnings.append(f"plan_search: LLM failed ({type(e).__name__}); used a default plan")
    return {"search_plan": sanitise_plan(plan, request), "fetch_attempt": 0, "warnings": warnings}


def default_plan(request: HiringRequest) -> SearchPlan:
    return SearchPlan(
        title_variants=[request.role],
        exclude_terms=[],
        where=request.location,
        country_code=request.country_code,
        max_days_old=30,
        target_postings=100,
        rationale="Default plan: the primary title only, last 30 days.",
    )


def sanitise_plan(plan: SearchPlan, request: HiringRequest) -> SearchPlan:
    """Clamp LLM choices to safe ranges; the request, not the LLM, decides the country."""
    variants = list(dict.fromkeys(v.strip() for v in plan.title_variants if v.strip()))
    if not variants:
        variants = [request.role]
    return plan.model_copy(
        update={
            "title_variants": variants[:5],
            "exclude_terms": [t.strip() for t in plan.exclude_terms if t.strip()][:5],
            "where": plan.where.strip() or request.location,
            "country_code": request.country_code,
            "max_days_old": max(7, min(plan.max_days_old, 90)),
            "target_postings": max(25, min(plan.target_postings, 250)),
        }
    )
