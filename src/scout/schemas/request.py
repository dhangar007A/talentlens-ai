"""Hiring request, intake assessment and clarification models."""

from typing import Literal

from pydantic import BaseModel, Field

CountryCode = Literal[
    "gb", "us", "at", "au", "be", "br", "ca", "ch", "de", "es",
    "fr", "in", "it", "mx", "nl", "nz", "pl", "sg", "za",
]  # fmt: skip
Seniority = Literal["intern", "junior", "mid", "senior", "lead", "executive"]
WorkMode = Literal["onsite", "hybrid", "remote"]


class HiringRequest(BaseModel):
    """The hiring request after parsing; the agent's best current understanding."""

    role: str = Field(
        description="Specific job title as employers would advertise it, e.g. 'Data Analyst'. "
        "Empty string if no role was given."
    )
    location: str = Field(
        description="Location as a job board search term, e.g. 'Bangalore', 'Austin, Texas', "
        "'Texas'. Empty string if no location was given."
    )
    country_code: CountryCode | None = Field(
        description="Adzuna country code for the location. Null if the location is missing, "
        "ambiguous between countries, or in a country Adzuna does not cover."
    )
    seniority: Seniority | None = Field(description="Seniority if stated or answered, else null.")
    work_mode: WorkMode | None = Field(description="Work mode if stated or answered, else null.")
    currency: str | None = Field(
        description="ISO currency code the user asked for, else null (local currency is used)."
    )


class ClarifyingQuestion(BaseModel):
    id: str = Field(description="Short stable id: 'q1', 'q2', 'q3'.")
    question: str = Field(description="One targeted question a recruiter can answer in seconds.")
    options: list[str] = Field(
        description="2-4 likely answers to offer as quick choices. Empty only for free-text answers."
    )


class IntakeAssessment(BaseModel):
    is_clear: bool = Field(
        description="True if role and location are specific enough to search and analyse one "
        "talent market. False if a clarifying question would materially change the result."
    )
    ambiguities: list[str] = Field(
        description="What is ambiguous and why, one short line each. Empty when clear."
    )
    questions: list[ClarifyingQuestion] = Field(
        description="1-3 questions resolving the ambiguities, most important first. "
        "Empty when is_clear is true."
    )
    assumptions: list[str] = Field(
        description="Defaults the agent applied instead of asking, e.g. 'Currency: INR (local)'."
    )


class IntakeResult(BaseModel):
    """LLM output of the intake step."""

    request: HiringRequest
    assessment: IntakeAssessment


class ClarificationQA(BaseModel):
    round: int
    question_id: str
    question: str
    answer: str
