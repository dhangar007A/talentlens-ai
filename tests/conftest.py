"""Shared test helpers: offline Adzuna client and a scripted fake LLM provider."""

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from scout.context import ScoutContext
from scout.tools.adzuna_client import AdzunaClient

os.environ["LANGSMITH_TRACING"] = "false"  # tests never send traces

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"adzuna_{name}.json").read_text(encoding="utf-8"))


def make_adzuna(handler: Callable[[httpx.Request], httpx.Response], **kwargs: Any) -> AdzunaClient:
    return AdzunaClient(
        "test-id", "test-key", transport=httpx.MockTransport(handler), retry_wait_s=0, **kwargs
    )


class FakeLLM:
    """Scripted stand-in for LLMProvider: returns queued outputs in order, per schema."""

    def __init__(self, structured: dict[type, list[Any]], tool_replies: list[AIMessage]) -> None:
        self._structured = {k: list(v) for k, v in structured.items()}
        self._tool_replies = list(tool_replies)

    def structured(self, schema: type) -> RunnableLambda:
        return RunnableLambda(lambda _: self._structured[schema].pop(0))

    def with_tools(self, tools: list) -> RunnableLambda:
        return RunnableLambda(lambda _: self._tool_replies.pop(0))


@pytest.fixture
def fixture_adzuna() -> AdzunaClient:
    data = load_fixture("software_engineer_texas")
    return make_adzuna(lambda request: httpx.Response(200, json=data))


def make_context(
    llm: FakeLLM,
    adzuna: AdzunaClient,
    *,
    review_plan: bool = False,
    user_id: str = "anonymous",
) -> ScoutContext:
    return ScoutContext(adzuna=adzuna, llm=llm, review_plan=review_plan, user_id=user_id)
