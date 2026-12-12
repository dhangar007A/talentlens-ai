"""fetch_agent + collect_postings: the tool-calling loop that gathers postings (SPEC M6).

fetch_agent asks the model (with search_jobs bound) what to call next; the ToolNode runs the
calls; routing.route_fetch_loop decides whether to loop again. collect_postings then moves the
tool artifacts (full postings) into state and clears the loop's messages.
"""

import logging
import uuid

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.runtime import Runtime

from scout.context import ScoutContext, resolve_context
from scout.prompts import fetch as prompt
from scout.schemas import FetchRecord, Posting
from scout.state import ScoutState
from scout.tools.jobs_tool import search_jobs

logger = logging.getLogger(__name__)


def fetch_agent(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    ctx = resolve_context(runtime.context)
    plan = state["search_plan"]
    history = state.get("messages", [])
    new_messages = []
    if not history:
        new_messages.append(
            HumanMessage(
                prompt.build_user_message(
                    plan,
                    state.get("fetch_attempt", 0),
                    len(state.get("postings", [])),
                    state.get("search_adjustments", []),
                )
            )
        )

    try:
        llm = ctx.llm.with_tools([search_jobs])
        reply = llm.invoke([SystemMessage(prompt.SYSTEM), *history, *new_messages])
    except Exception as e:
        logger.exception("fetch_agent LLM call failed")
        warning = f"fetch_agent: LLM failed ({type(e).__name__})"
        if history:
            reply = AIMessage(content="Stopping: the model is unavailable.")
        else:
            # Without the model, still fetch the primary title so the run has evidence.
            reply = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_jobs",
                        "args": {"query": plan.title_variants[0], "pages": 2},
                        "id": f"fallback-{uuid.uuid4().hex[:8]}",
                    }
                ],
            )
            warning += "; fetched the primary title without it"
        return {"messages": [*new_messages, reply], "warnings": [warning]}

    return {"messages": [*new_messages, reply]}


def collect_postings(state: ScoutState) -> dict:
    """Move postings from tool artifacts into state (deduped by the reducer) and reset the loop."""
    records: list[FetchRecord] = []
    postings: list[Posting] = []
    for message in state.get("messages", []):
        if isinstance(message, ToolMessage) and isinstance(message.artifact, dict):
            records.append(FetchRecord.model_validate(message.artifact["record"]))
            postings.extend(Posting.model_validate(p) for p in message.artifact["postings"])

    warnings = [f"search '{r.query}' failed: {r.error}" for r in records if r.error]
    if not records:
        warnings.append(
            f"fetch attempt {state.get('fetch_attempt', 0)}: the model made no searches"
        )
    return {
        "postings": postings,
        "fetch_log": records,
        "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],
        "warnings": warnings,
    }
