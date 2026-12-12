"""Routing decisions. Pure functions of state; every branch in the graph is decided here."""

from typing import Literal

from langchain_core.messages import AIMessage, ToolMessage

from scout.config import MAX_CLARIFY_ROUNDS, MAX_TOOL_CALLS_PER_ATTEMPT
from scout.state import ScoutState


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


def route_fetch_loop(state: ScoutState) -> Literal["tools", "collect_postings"]:
    """Run the model's tool calls until it stops calling tools or the call budget is spent."""
    messages = state.get("messages", [])
    last = messages[-1] if messages else None
    calls_made = sum(isinstance(m, ToolMessage) for m in messages)
    if isinstance(last, AIMessage) and last.tool_calls and calls_made < MAX_TOOL_CALLS_PER_ATTEMPT:
        return "tools"
    return "collect_postings"
