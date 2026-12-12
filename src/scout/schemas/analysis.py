"""Per-posting LLM extraction (input to analysis) and the computed market statistics (output)."""

from datetime import datetime

from pydantic import BaseModel, Field

from scout.schemas.request import Seniority, WorkMode

# ---- LLM output of analyse_batch -------------------------------------------------------------


class PostingExtraction(BaseModel):
    posting_id: str = Field(description="The id of the posting exactly as given.")
    is_relevant: bool = Field(
        description="True if the posting is genuinely for the requested role family (any "
        "seniority). False for different occupations, gig/annotation/training work, or postings "
        "that only mention the role in passing."
    )
    skills: list[str] = Field(
        description="Up to 12 concrete skills the posting asks for: tools, languages, platforms, "
        "methods, certifications, domain knowledge. Use the standard name ('PostgreSQL' not "
        "'Postgres', 'Power BI' not 'PowerBI'). Skip generic traits like 'team player'. Empty if "
        "the text names none."
    )
    seniority: Seniority | None = Field(
        description="Seniority stated or clearly implied by title/text, else null."
    )
    work_mode: WorkMode | None = Field(description="Work mode if stated, else null.")


class BatchExtraction(BaseModel):
    extractions: list[PostingExtraction] = Field(
        description="Exactly one entry per posting in the input, same ids."
    )


class BatchResult(BaseModel):
    """What one analyse_batch worker contributes to state."""

    batch_index: int
    posting_ids: list[str]
    extractions: list[PostingExtraction]
    error: str | None = None


# ---- Deterministic statistics ----------------------------------------------------------------


class CountShare(BaseModel):
    name: str
    count: int
    share: float  # count / base population of the stat (stated where used)
    posting_ids: list[str] = []  # sample evidence (up to 5)


class MarketBaseline(BaseModel):
    """All-jobs totals for the same location + window, for outlook ratios (DECISIONS D13)."""

    where: str
    max_days_old: int
    total_count: int
    mean_salary: float | None


class DemandStats(BaseModel):
    relevant_postings: int
    excluded_irrelevant: int  # dropped by the LLM relevance check
    adzuna_total_ads: int | None  # Adzuna's count for the main query (not all fetched)
    date_window_days: int
    posted_last_7d: int
    posted_last_14d: int
    share_last_7d: float
    median_age_days: float | None
    unique_employers: int
    top_employers: list[CountShare]  # share of relevant postings
    top5_employer_share: float
    multi_city_postings: int  # requisitions advertised in more than one city
    seniority_mix: list[CountShare]  # share of postings with a stated seniority
    work_mode_mix: list[CountShare]


class SalaryStats(BaseModel):
    currency: str
    period: str = "annual"
    postings: int
    with_salary: int
    predicted_excluded: int  # Adzuna-estimated salaries, not used (DECISIONS D8)
    disclosed: int
    disclosure_share: float  # disclosed / postings
    used: int  # disclosed after outlier removal
    outliers_removed: int
    median: float | None
    p25: float | None
    p75: float | None
    minimum: float | None
    maximum: float | None
    conversions: list[str]  # e.g. "3 hourly values annualised x2080"
    posting_ids: list[str]  # sample evidence


class SkillStats(BaseModel):
    analysed_postings: int  # relevant postings with an extraction (share base)
    postings_with_skills: int
    distinct_skills: int
    top_skills: list[CountShare]


class OutlookSignals(BaseModel):
    role_total_ads: int | None
    baseline_total_ads: int | None
    demand_share: float | None  # role ads / all ads in the location
    role_mean_salary: float | None  # Adzuna mean incl. predicted
    baseline_mean_salary: float | None
    pay_premium: float | None  # role mean / all-jobs mean
    share_last_7d: float
    senior_share: float | None  # senior+lead+executive among postings with stated seniority


class MarketStats(BaseModel):
    computed_at: datetime
    demand: DemandStats
    salary: SalaryStats
    skills: SkillStats
    signals: OutlookSignals
    data_notes: list[str]  # caveats a reader must know (thin data, failed batches, ...)
