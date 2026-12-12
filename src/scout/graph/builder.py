"""The only place nodes and edges are defined (docs/ARCHITECTURE.md §2)."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.store.base import BaseStore

from scout.context import ScoutContext
from scout.graph.nodes import (
    analyse_batch,
    broaden_search,
    clarify,
    collect_postings,
    fetch_agent,
    finalize,
    intake,
    load_preferences,
    merge_analysis,
    plan_search,
    prepare_analysis,
    reject_request,
    review_plan,
    write_brief,
)
from scout.graph.routing import (
    fan_out_batches,
    route_after_coverage,
    route_after_intake,
    route_after_plan,
    route_fetch_loop,
)
from scout.state import ScoutInput, ScoutState
from scout.tools.jobs_tool import search_jobs


def build_graph(
    checkpointer: BaseCheckpointSaver | None = None, store: BaseStore | None = None
) -> CompiledStateGraph:
    g = StateGraph(ScoutState, context_schema=ScoutContext, input_schema=ScoutInput)

    # Intake + clarification
    g.add_node("load_preferences", load_preferences)
    g.add_node("intake", intake)
    g.add_node("clarify", clarify)
    g.add_node("reject_request", reject_request)
    # Planning + fetching
    g.add_node("plan_search", plan_search)
    g.add_node("review_plan", review_plan)
    g.add_node("fetch_agent", fetch_agent)
    g.add_node("tools", ToolNode([search_jobs]))
    g.add_node("collect_postings", collect_postings)
    g.add_node("broaden_search", broaden_search)
    # Analysis + output
    g.add_node("prepare_analysis", prepare_analysis)
    g.add_node("analyse_batch", analyse_batch)
    g.add_node("merge_analysis", merge_analysis)
    g.add_node("write_brief", write_brief)
    g.add_node("finalize", finalize)

    g.add_edge(START, "load_preferences")
    g.add_edge("load_preferences", "intake")
    g.add_conditional_edges("intake", route_after_intake)
    g.add_edge("clarify", "intake")
    g.add_edge("reject_request", END)

    g.add_conditional_edges("plan_search", route_after_plan)
    g.add_edge("review_plan", "fetch_agent")
    g.add_conditional_edges("fetch_agent", route_fetch_loop)
    g.add_edge("tools", "fetch_agent")
    g.add_conditional_edges("collect_postings", route_after_coverage)
    g.add_edge("broaden_search", "fetch_agent")

    g.add_conditional_edges(
        "prepare_analysis", fan_out_batches, ["analyse_batch", "merge_analysis"]
    )
    g.add_edge("analyse_batch", "merge_analysis")
    g.add_edge("merge_analysis", "write_brief")
    g.add_edge("write_brief", "finalize")
    g.add_edge("finalize", END)

    return g.compile(checkpointer=checkpointer, store=store, name="talent_market_scout")
