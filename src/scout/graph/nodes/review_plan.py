"""review_plan: pause so the user can approve or edit the search plan (SPEC G3).

Interrupt-only: no I/O or LLM calls before interrupt(). The plan was drafted by plan_search.
Enabled by route_after_plan when runtime context.review_plan is True.
"""

from typing import Any

from langgraph.types import interrupt

from scout.graph.nodes.plan import sanitise_plan
from scout.schemas.plan import PlanReview
from scout.state import ScoutState

_EDITABLE = (
    "title_variants",
    "exclude_terms",
    "where",
    "max_days_old",
    "target_postings",
    "rationale",
)


def review_plan(state: ScoutState) -> dict:
    plan = state["search_plan"]
    resume_value = interrupt({"type": "plan_review", "plan": plan.model_dump()})
    action, edits = parse_plan_resume(resume_value)
    if action == "edit" and edits:
        updated = sanitise_plan(plan.model_copy(update=edits), state["request"])
        changed = [k for k in edits if getattr(plan, k) != getattr(updated, k)]
        return {
            "search_plan": updated,
            "plan_review": PlanReview(
                action="edit", note=", ".join(changed) if changed else "edited"
            ),
        }
    return {"plan_review": PlanReview(action="approve", note="approved as proposed")}


def parse_plan_resume(resume_value: Any) -> tuple[str, dict]:
    """Accept {"action": "approve"|"edit", "plan": {...}} or the strings "approve" / "edit"."""
    if isinstance(resume_value, str):
        action = resume_value.strip().lower()
        return ("edit" if action == "edit" else "approve", {})
    if not isinstance(resume_value, dict):
        return "approve", {}
    action = str(resume_value.get("action") or "approve").strip().lower()
    raw_plan = resume_value.get("plan")
    if action != "edit" or not isinstance(raw_plan, dict):
        return "approve", {}
    edits = {k: raw_plan[k] for k in _EDITABLE if k in raw_plan and raw_plan[k] is not None}
    if "title_variants" in edits and isinstance(edits["title_variants"], str):
        edits["title_variants"] = [
            t.strip() for t in edits["title_variants"].split(",") if t.strip()
        ]
    if "exclude_terms" in edits and isinstance(edits["exclude_terms"], str):
        edits["exclude_terms"] = [t.strip() for t in edits["exclude_terms"].split(",") if t.strip()]
    return "edit", edits
