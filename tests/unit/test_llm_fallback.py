"""G5: the primary model is retried once on malformed output, then the fallback model answers."""

from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import RunnableLambda

from scout.config import Settings
from scout.llm import LLMProvider
from scout.schemas.brief import InsightText


class StubChat:
    def __init__(self, model: str, calls: list[str]) -> None:
        self.model, self.calls = model, calls

    def with_structured_output(self, schema, **_):
        def run(_input):
            self.calls.append(self.model)
            if self.model == "primary":
                raise OutputParserException("malformed JSON")
            return schema(id="x", finding="ok")

        return RunnableLambda(run)


def test_structured_retries_primary_then_uses_fallback(monkeypatch):
    settings = Settings(
        openai_api_key="test", openai_model="primary", openai_fallback_model="fallback",
        adzuna_app_id="id", adzuna_app_key="key",
    )  # fmt: skip
    calls: list[str] = []
    provider = LLMProvider(settings)
    monkeypatch.setattr(provider, "_chat", lambda model: StubChat(model, calls))

    result = provider.structured(InsightText).invoke("hi")

    assert result == InsightText(id="x", finding="ok")
    assert calls == ["primary", "primary", "fallback"]
