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
from scout.schemas.analysis import BatchResult, MarketBaseline, MarketStats
from scout.schemas.brief import BriefDraft, BriefEvidence, MarketBrief
from scout.schemas.plan import PlanReview
from scout.schemas.preferences import UserPreferences


class ScoutInput(TypedDict):
    raw_request: str


class ScoutState(TypedDict, total=False):
    # Intake + clarification
    raw_request: str
    request: HiringRequest | None
    assessment: IntakeAssessment | None
    clarifications: Annotated[list[ClarificationQA], operator.add]
    clarify_rounds: int
    preferences: UserPreferences | None  # remembered from the Store for this user_id

    # Planning + fetching
    search_plan: SearchPlan | None
    search_adjustments: Annotated[list[str], operator.add]  # what each broadening changed
    plan_review: PlanReview | None
    messages: Annotated[list[AnyMessage], add_messages]  # fetch loop only, cleared per attempt
    fetch_attempt: int
    fetch_log: Annotated[list[FetchRecord], operator.add]
    postings: Annotated[list[Posting], merge_postings]
    market_baseline: MarketBaseline | None

    # Analysis
    batch_results: Annotated[list[BatchResult], operator.add]  # fan-in from parallel workers
    stats: MarketStats | None
    evidence: BriefEvidence | None  # insight candidates, outlook, band: what the brief may say

    # Output
    brief_draft: BriefDraft | None  # LLM wording, validated by finalize
    brief: MarketBrief | None
    brief_markdown: str | None
    warnings: Annotated[list[str], operator.add]
