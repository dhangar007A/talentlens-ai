"""Routing decisions. Pure functions of state; every branch in the graph is decided here."""

from typing import Literal

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Send

from scout.config import (
    BATCH_SIZE,
    MAX_CLARIFY_ROUNDS,
    MAX_FETCH_RETRIES,
    MAX_TOOL_CALLS_PER_ATTEMPT,
    MIN_POSTINGS,
)
from scout.context import ScoutContext, resolve_context
from scout.state import ScoutState

# Errors where fetching again cannot help. Rate-limit and 5xx have already been retried
# inside the Adzuna client; broadening would hit the same wall.
FATAL_FETCH_ERRORS = (
    "AdzunaAuthError",
    "AdzunaBudgetExceeded",
    "AdzunaRateLimitError",
    "AdzunaUpstreamError",
)


def route_after_intake(state: ScoutState) -> Literal["clarify", "plan_search", "reject_request"]:
    """Decision #1: is the request clear? If not, pause and ask (bounded by MAX_CLARIFY_ROUNDS)."""
    assessment = state.get("assessment")
    request = state.get("request")
    if (
        assessment is not None
        and not assessment.is_clear
        and assessment.questions
        and state.get("clarify_rounds", 0) < MAX_CLARIFY_ROUNDS
    ):
        return "clarify"
    if request is None or not request.role.strip() or request.country_code is None:
        return "reject_request"
    return "plan_search"


def route_after_plan(
    state: ScoutState, runtime: Runtime[ScoutContext]
) -> Literal["review_plan", "fetch_agent"]:
    """Optional HITL: pause for plan approval when the run was started with review_plan=True."""
    ctx = resolve_context(runtime.context)
    return "review_plan" if ctx.review_plan else "fetch_agent"


def route_fetch_loop(state: ScoutState) -> Literal["tools", "collect_postings"]:
    """Run the model's tool calls until it stops calling tools or the call budget is spent."""
    messages = state.get("messages", [])
    last = messages[-1] if messages else None
    calls_made = sum(isinstance(m, ToolMessage) for m in messages)
    if isinstance(last, AIMessage) and last.tool_calls and calls_made < MAX_TOOL_CALLS_PER_ATTEMPT:
        return "tools"
    return "collect_postings"


def route_after_coverage(state: ScoutState) -> Literal["broaden_search", "prepare_analysis"]:
    """Decision #2: enough postings? If not, broaden and fetch again (at most MAX_FETCH_RETRIES)."""
    if len(state.get("postings", [])) >= MIN_POSTINGS:
        return "prepare_analysis"
    if state.get("fetch_attempt", 0) >= MAX_FETCH_RETRIES:
        return "prepare_analysis"
    if any((r.error or "").startswith(FATAL_FETCH_ERRORS) for r in state.get("fetch_log", [])):
        return "prepare_analysis"
    return "broaden_search"


def fan_out_batches(state: ScoutState) -> list[Send] | Literal["merge_analysis"]:
    """Split postings into batches and analyse them in parallel (one Send per batch)."""
    postings = state.get("postings", [])
    if not postings:
        return "merge_analysis"
    return [
        Send(
            "analyse_batch",
            {
                "batch": postings[i : i + BATCH_SIZE],
                "batch_index": i // BATCH_SIZE,
                "request": state["request"],
            },
        )
        for i in range(0, len(postings), BATCH_SIZE)
    ]
