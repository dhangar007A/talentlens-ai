"""HTTP contracts for the Talent Market Scout API (docs/ARCHITECTURE.md §10)."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from scout.schemas.brief import MarketBrief
from scout.schemas.preferences import UserPreferences

RunStatus = Literal["running", "interrupted", "completed", "failed"]


class StartRunBody(BaseModel):
    request: str = Field(
        min_length=1, description='Hiring request, e.g. "Data Analyst, Bangalore".'
    )
    user_id: str = "anonymous"
    review_plan: bool = False
    access_code: str | None = None


class ResumeBody(BaseModel):
    resume: Any  # {"answers": {...}} or {"action": "approve"|"edit", "plan": {...}}
    access_code: str | None = None


class RunResponse(BaseModel):
    thread_id: str
    status: RunStatus
    interrupt: dict | None = None
    brief: MarketBrief | None = None
    brief_markdown: str | None = None
    progress: list[str] = Field(default_factory=list)
    error: str | None = None


class GraphResponse(BaseModel):
    mermaid: str


class HealthResponse(BaseModel):
    ok: bool
    service: str = "talent-market-scout"


class PreferencesBody(UserPreferences):
    pass
