"""Checkpointer factory. Our state holds Pydantic models, which the checkpoint serializer must be
told it may restore (LangGraph blocks unregistered types from being deserialized)."""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

STATE_MODEL_MODULES = [
    ("scout.schemas.request", "HiringRequest"),
    ("scout.schemas.request", "IntakeAssessment"),
    ("scout.schemas.request", "ClarifyingQuestion"),
    ("scout.schemas.request", "ClarificationQA"),
    ("scout.schemas.plan", "SearchPlan"),
    ("scout.schemas.posting", "Posting"),
    ("scout.schemas.posting", "FetchRecord"),
]


def make_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=STATE_MODEL_MODULES)


def make_checkpointer() -> InMemorySaver:
    return InMemorySaver(serde=make_serializer())
