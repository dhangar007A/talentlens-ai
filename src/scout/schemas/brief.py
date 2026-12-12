"""The market brief (final output), the evidence it is built from, and the LLM's writing draft."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from scout.schemas.analysis import CountShare

Confidence = Literal["High", "Medium", "Low"]
Dimension = Literal["demand", "compensation", "skills"]
OutlookRating = Literal["Favourable", "Competitive", "Hard to fill"]

# ---- Evidence: computed in code by analysis/insights.py ---------------------------------------


class InsightCandidate(BaseModel):
    """One finding with its numbers, confidence and evidence, before the LLM words it."""

    id: str
    dimension: Dimension
    fact: str  # template sentence containing the numbers; also the fallback wording
    confidence: Confidence
    confidence_reason: str
    evidence_count: int
    posting_ids: list[str]
    caveat: str | None = None


class SalaryBand(BaseModel):
    currency: str
    period: str
    p25: float
    median: float
    p75: float
    based_on: int  # disclosed salaries used


class OutlookAssessment(BaseModel):
    rating: OutlookRating
    confidence: Confidence
    score: int
    signals: list[str]  # human-readable signal lines, with numbers
    default_reason: str


class BriefEvidence(BaseModel):
    candidates: list[InsightCandidate]
    outlook: OutlookAssessment
    top_titles: list[CountShare]
    top_skills: list[str]
    salary_band: SalaryBand | None


# ---- LLM output of write_brief --------------------------------------------------------------


class InsightText(BaseModel):
    id: str = Field(description="The id of the fact this finding rewrites, exactly as given.")
    finding: str = Field(
        description="One or two plain sentences for a hiring client stating the fact and why it "
        "matters. Keep the key numbers exactly as written in the fact."
    )


class BriefDraft(BaseModel):
    summary: str = Field(
        description="2-3 sentences on the market for this role and location: size, pay, "
        "competitiveness. Only numbers that appear in the input."
    )
    insights: list[InsightText] = Field(description="Exactly one entry per fact, same ids.")
    recommended_title: str = Field(
        description="Job title to advertise: the most common real title from top_titles that fits "
        "the request (keep seniority only if the request specified it)."
    )
    title_rationale: str = Field(description="One sentence on why this title.")
    lead_skills: list[str] = Field(
        description="3-6 skills from top_skills, exactly as written there, to lead the job "
        "description with; most in-demand and role-defining first."
    )
    skills_rationale: str = Field(description="One sentence on why these skills.")
    outlook_reason: str = Field(
        description="One line explaining the given outlook rating from the given signals. Do not "
        "change the rating."
    )


# ---- Final brief ----------------------------------------------------------------------------


class Insight(BaseModel):
    id: str
    dimension: Dimension
    finding: str
    confidence: Confidence
    confidence_reason: str
    evidence_count: int  # postings (or salaries) behind the finding
    posting_ids: list[str]  # sample of supporting Adzuna posting ids
    caveat: str | None = None


class Recommendations(BaseModel):
    job_title: str
    title_rationale: str
    salary_band: SalaryBand | None
    salary_guidance: str
    lead_skills: list[str]
    skills_rationale: str


class HiringOutlook(BaseModel):
    rating: OutlookRating
    reason: str
    confidence: Confidence
    signals: list[str]


class QA(BaseModel):
    question: str
    answer: str


class RunNotes(BaseModel):
    request: str
    questions_asked: list[QA]
    postings_fetched: int  # unique postings after dedupe
    postings_analysed: int  # judged relevant and used for the brief
    searches: list[str]
    search_adjustments: list[str]
    assumptions: list[str]
    data_notes: list[str]
    warnings: list[str]


class SourcePosting(BaseModel):
    """A posting cited as evidence by an insight, so every finding traces to a real ad."""

    id: str
    title: str
    company: str | None
    location: str | None
    posted: str | None  # ISO date
    url: str | None


class MarketBrief(BaseModel):
    role: str
    location: str
    country_code: str
    date_window_days: int
    generated_at: datetime
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    sources: list[SourcePosting]
