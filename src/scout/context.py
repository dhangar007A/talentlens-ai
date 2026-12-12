"""Per-run dependencies passed through LangGraph's runtime context (docs/DECISIONS.md D12).

State holds data only; clients and models live here so state stays serialisable and tests can
inject fakes.
"""

from dataclasses import dataclass
from typing import Any

from scout.config import PROJECT_ROOT, Settings, get_settings
from scout.llm import LLMProvider
from scout.tools.adzuna_client import AdzunaClient


@dataclass
class ScoutContext:
    adzuna: AdzunaClient
    llm: Any  # LLMProvider or a test fake with .structured() and .with_tools()
    review_plan: bool = False
    user_id: str = "anonymous"


def build_context(
    settings: Settings | None = None, *, review_plan: bool = False, user_id: str = "anonymous"
) -> ScoutContext:
    settings = settings or get_settings()
    adzuna = AdzunaClient(
        settings.adzuna_app_id,
        settings.adzuna_app_key.get_secret_value(),
        max_requests=settings.adzuna_max_requests_per_run,
        timeout_s=settings.adzuna_timeout_s,
        cache_dir=PROJECT_ROOT / ".cache" / "adzuna" if settings.adzuna_cache else None,
    )
    return ScoutContext(
        adzuna=adzuna, llm=LLMProvider(settings), review_plan=review_plan, user_id=user_id
    )


def resolve_context(context: Any) -> ScoutContext:
    """Return the run's context, or a default one (LangGraph Studio passes no ScoutContext)."""
    if isinstance(context, ScoutContext):
        return context
    return build_context()
