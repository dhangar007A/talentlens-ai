"""Graph state. Field-by-field rationale: docs/ARCHITECTURE.md §3."""

import operator
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from scout.analysis.dedupe import merge_postings
from scout.schemas import (
    ClarificationQA,
    FetchRecord,
    HiringRequest,
    IntakeAssessment,
    Posting,
    SearchPlan,
)


class ScoutInput(TypedDict):
    raw_request: str


class ScoutState(TypedDict, total=False):
    # Intake + clarification
    raw_request: str
    request: HiringRequest | None
    assessment: IntakeAssessment | None
    clarifications: Annotated[list[ClarificationQA], operator.add]
    clarify_rounds: int

    # Planning + fetching
    search_plan: SearchPlan | None
    messages: Annotated[list[AnyMessage], add_messages]  # fetch loop only, cleared per attempt
    fetch_attempt: int
    fetch_log: Annotated[list[FetchRecord], operator.add]
    postings: Annotated[list[Posting], merge_postings]

    # Output
    brief_markdown: str | None
    warnings: Annotated[list[str], operator.add]
