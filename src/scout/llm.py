"""LLM factory: one place that decides models, retries and the fallback model (docs/DECISIONS.md D2)."""

from collections.abc import Sequence
from typing import Any, TypeVar

from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from scout.config import Settings

T = TypeVar("T", bound=BaseModel)


class LLMProvider:
    """Builds runnables for the two ways nodes use the LLM: structured output and tool calling.

    Each runnable retries once on the primary model, then falls back to the fallback model.
    Tests substitute a fake provider with the same two methods.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _chat(self, model: str) -> ChatOpenAI:
        return ChatOpenAI(
            model=model,
            temperature=0,
            api_key=self._settings.openai_api_key,
            timeout=60,
            max_retries=2,
        )

    def structured(self, schema: type[T]) -> Runnable[Any, T]:
        def build(model: str) -> Runnable:
            return (
                self._chat(model)
                .with_structured_output(schema, method="json_schema", strict=True)
                .with_retry(stop_after_attempt=2)
            )

        primary = build(self._settings.openai_model)
        return primary.with_fallbacks([build(self._settings.openai_fallback_model)])

    def with_tools(self, tools: Sequence[BaseTool]) -> Runnable:
        def build(model: str) -> Runnable:
            return self._chat(model).bind_tools(tools).with_retry(stop_after_attempt=2)

        primary = build(self._settings.openai_model)
        return primary.with_fallbacks([build(self._settings.openai_fallback_model)])
