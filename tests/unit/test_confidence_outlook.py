from datetime import UTC, datetime

import pytest

from scout.analysis.confidence import cap, salary_confidence, volume_confidence
from scout.analysis.outlook import assess_outlook
from scout.schemas.analysis import (
    DemandStats,
    MarketStats,
    OutlookSignals,
    SalaryStats,
    SkillStats,
)


@pytest.mark.parametrize(
    ("n", "level"), [(0, "Low"), (9, "Low"), (10, "Medium"), (29, "Medium"), (30, "High")]
)
def test_volume_confidence_thresholds(n, level):
    assert volume_confidence(n)[0] == level


def test_salary_confidence_downgrades_wide_spread():
    assert salary_confidence(25, 90, 100, 110)[0] == "High"
    level, reason = salary_confidence(25, 50, 100, 150)
    assert level == "Medium" and "wide" in reason
    assert salary_confidence(3, None, None, None)[0] == "Low"


def test_cap():
    assert cap("High", "Medium") == "Medium"
    assert cap("Low", "Medium") == "Low"


def stats(
    n=150, employers=80, fresh=0.6, share=0.03, premium=1.8, senior=0.8, base_total=10_000
) -> MarketStats:
    demand = DemandStats(
        relevant_postings=n, excluded_irrelevant=0, adzuna_total_ads=n, date_window_days=30,
        posted_last_7d=int(n * fresh), posted_last_14d=n, share_last_7d=fresh, median_age_days=5,
        unique_employers=employers, top_employers=[], top5_employer_share=0.2, multi_city_postings=0,
        seniority_mix=[], work_mode_mix=[],
    )  # fmt: skip
    salary = SalaryStats(
        currency="USD", postings=n, with_salary=0, predicted_excluded=0, disclosed=0,
        disclosure_share=0, used=0, outliers_removed=0, median=None, p25=None, p75=None,
        minimum=None, maximum=None, conversions=[], posting_ids=[],
    )  # fmt: skip
    signals = OutlookSignals(
        role_total_ads=n, baseline_total_ads=base_total, demand_share=share, role_mean_salary=1,
        baseline_mean_salary=1, pay_premium=premium, share_last_7d=fresh, senior_share=senior,
    )  # fmt: skip
    skills = SkillStats(
        analysed_postings=n, postings_with_skills=0, distinct_skills=0, top_skills=[]
    )
    return MarketStats(
        computed_at=datetime.now(UTC),
        demand=demand,
        salary=salary,
        skills=skills,
        signals=signals,
        data_notes=[],
    )


def test_hot_market_is_hard_to_fill_with_high_confidence():
    outlook = assess_outlook(stats())
    assert outlook.rating == "Hard to fill"
    assert outlook.score == 5 and outlook.confidence == "High"
    assert len(outlook.signals) == 5


def test_quiet_market_is_favourable():
    outlook = assess_outlook(stats(n=40, fresh=0.1, share=0.003, premium=0.9, senior=0.3))
    assert outlook.rating == "Favourable"
    assert outlook.score == -3


def test_middle_market_is_competitive():
    assert (
        assess_outlook(stats(n=60, fresh=0.3, share=0.01, premium=1.6, senior=0.7)).rating
        == "Competitive"
    )


def test_too_few_postings_gives_neutral_low_confidence_rating():
    outlook = assess_outlook(stats(n=4, premium=3.0))
    assert outlook.rating == "Competitive" and outlook.confidence == "Low"
    assert "too few" in outlook.default_reason


def test_missing_signals_lower_confidence():
    outlook = assess_outlook(stats(n=40, share=None, premium=None, senior=None))
    assert outlook.confidence == "Low"
