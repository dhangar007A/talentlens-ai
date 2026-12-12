"""Checkpointer factory. Our state holds Pydantic models, which the checkpoint serializer must be
told it may restore (LangGraph blocks unregistered types from being deserialized)."""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.store.memory import InMemoryStore

STATE_MODEL_MODULES = [
    ("scout.schemas.request", "HiringRequest"),
    ("scout.schemas.request", "IntakeAssessment"),
    ("scout.schemas.request", "ClarifyingQuestion"),
    ("scout.schemas.request", "ClarificationQA"),
    ("scout.schemas.plan", "SearchPlan"),
    ("scout.schemas.plan", "PlanReview"),
    ("scout.schemas.preferences", "UserPreferences"),
    ("scout.schemas.posting", "Posting"),
    ("scout.schemas.posting", "FetchRecord"),
    ("scout.schemas.analysis", "PostingExtraction"),
    ("scout.schemas.analysis", "BatchResult"),
    ("scout.schemas.analysis", "CountShare"),
    ("scout.schemas.analysis", "MarketBaseline"),
    ("scout.schemas.analysis", "DemandStats"),
    ("scout.schemas.analysis", "SalaryStats"),
    ("scout.schemas.analysis", "SkillStats"),
    ("scout.schemas.analysis", "OutlookSignals"),
    ("scout.schemas.analysis", "MarketStats"),
    ("scout.schemas.brief", "InsightCandidate"),
    ("scout.schemas.brief", "SalaryBand"),
    ("scout.schemas.brief", "OutlookAssessment"),
    ("scout.schemas.brief", "BriefEvidence"),
    ("scout.schemas.brief", "InsightText"),
    ("scout.schemas.brief", "BriefDraft"),
    ("scout.schemas.brief", "Insight"),
    ("scout.schemas.brief", "Recommendations"),
    ("scout.schemas.brief", "HiringOutlook"),
    ("scout.schemas.brief", "QA"),
    ("scout.schemas.brief", "RunNotes"),
    ("scout.schemas.brief", "SourcePosting"),
    ("scout.schemas.brief", "MarketBrief"),
]


def make_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=STATE_MODEL_MODULES)


def make_checkpointer() -> InMemorySaver:
    return InMemorySaver(serde=make_serializer())


def make_store() -> InMemoryStore:
    return InMemoryStore()
