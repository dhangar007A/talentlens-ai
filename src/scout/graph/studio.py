"""Entry point for LangGraph Studio (`uv run langgraph dev`); Studio supplies its own checkpointer."""

from scout.config import get_settings
from scout.graph.builder import build_graph

get_settings()
graph = build_graph()
