"""Long-term user preferences, persisted in the LangGraph Store across runs."""

from pydantic import BaseModel, Field

from scout.schemas.request import CountryCode, Seniority, WorkMode


class UserPreferences(BaseModel):
    country_code: CountryCode | None = Field(default=None, description="Last country searched.")
    currency: str | None = Field(default=None, description="Preferred currency for pay figures.")
    seniority: Seniority | None = Field(
        default=None, description="Default seniority if the request omits it."
    )
    work_mode: WorkMode | None = Field(
        default=None, description="Default work mode if the request omits it."
    )
    default_where: str | None = Field(default=None, description="Last location searched.")
