"""The only place nodes and edges are defined (docs/ARCHITECTURE.md §2)."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.store.base import BaseStore

from scout.context import ScoutContext
from scout.graph.nodes import (
    clarify,
    collect_postings,
    fetch_agent,
    intake,
    plan_search,
    reject_request,
    write_brief,
)
from scout.graph.routing import route_after_intake, route_fetch_loop
from scout.state import ScoutInput, ScoutState
from scout.tools.jobs_tool import search_jobs


def build_graph(
    checkpointer: BaseCheckpointSaver | None = None, store: BaseStore | None = None
) -> CompiledStateGraph:
    g = StateGraph(ScoutState, context_schema=ScoutContext, input_schema=ScoutInput)

    g.add_node("intake", intake)
    g.add_node("clarify", clarify)
    g.add_node("reject_request", reject_request)
    g.add_node("plan_search", plan_search)
    g.add_node("fetch_agent", fetch_agent)
    g.add_node("tools", ToolNode([search_jobs]))
    g.add_node("collect_postings", collect_postings)
    g.add_node("write_brief", write_brief)

    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake)
    g.add_edge("clarify", "intake")
    g.add_edge("plan_search", "fetch_agent")
    g.add_conditional_edges("fetch_agent", route_fetch_loop)
    g.add_edge("tools", "fetch_agent")
    g.add_edge("collect_postings", "write_brief")
    g.add_edge("write_brief", END)
    g.add_edge("reject_request", END)

    return g.compile(checkpointer=checkpointer, store=store, name="talent_market_scout")
