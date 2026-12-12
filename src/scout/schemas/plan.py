"""Search plan model."""

from pydantic import BaseModel, Field

from scout.schemas.request import CountryCode


class SearchPlan(BaseModel):
    title_variants: list[str] = Field(
        description="1-5 job titles employers actually use for this role, primary title first. "
        "Include common synonyms and spelling variants, not adjacent roles."
    )
    exclude_terms: list[str] = Field(
        description="0-5 words that mark postings from the wrong role family, "
        "e.g. ['civil', 'mechanical'] for software engineers. Empty if not needed."
    )
    where: str = Field(description="Location search term passed to the jobs API.")
    country_code: CountryCode = Field(description="Adzuna country code for the location.")
    max_days_old: int = Field(description="Only postings newer than this many days (7-90).")
    target_postings: int = Field(description="How many unique postings to aim for (50-250).")
    rationale: str = Field(description="One sentence explaining the choices above.")
