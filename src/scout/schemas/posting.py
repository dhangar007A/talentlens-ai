"""Normalised job posting and fetch log models."""

from datetime import datetime

from pydantic import BaseModel


class Posting(BaseModel):
    id: str
    title: str
    company: str | None = None
    location: str | None = None
    cities: list[str] = []  # every location this requisition was posted in (after dedupe)
    created: datetime | None = None
    description: str = ""  # Adzuna snippet, truncated at 500 chars
    salary_min: float | None = None
    salary_max: float | None = None
    salary_is_predicted: bool = False  # True = Adzuna's estimate, not employer-disclosed
    contract_time: str | None = None
    contract_type: str | None = None
    category: str | None = None
    url: str | None = None
    query: str = ""  # search term that found it


class FetchRecord(BaseModel):
    """One search_jobs tool call: what was asked and what came back."""

    attempt: int
    query: str
    where: str
    country_code: str
    max_days_old: int
    pages_requested: int
    pages_fetched: int = 0
    results: int = 0
    relevant: int = 0  # results whose title matches the query or a planned title variant
    total_count: int | None = None  # Adzuna's total matching ads (market-size signal)
    mean_salary: float | None = None
    error: str | None = None
