"""Salary statistics from disclosed (non-predicted) salaries, normalised to annual pay."""

import statistics

from scout.schemas.analysis import SalaryStats
from scout.schemas.posting import Posting

MIN_SALARIES_FOR_BAND = 5
MIN_SALARIES_FOR_OUTLIER_REMOVAL = 8

# Values below `hourly_below` are read as hourly, below `monthly_below` as monthly, else annual.
# Adzuna fields are nominally annual; these catch mislabelled values (docs/ADZUNA_API.md).
_PERIOD_THRESHOLDS: dict[str, tuple[float, float]] = {
    "USD": (300, 12_000),
    "GBP": (300, 12_000),
    "EUR": (300, 12_000),
    "CAD": (300, 12_000),
    "AUD": (300, 12_000),
    "NZD": (300, 12_000),
    "SGD": (300, 12_000),
    "CHF": (300, 12_000),
    "INR": (2_000, 100_000),
    "BRL": (500, 40_000),
    "MXN": (1_000, 100_000),
    "PLN": (500, 40_000),
    "ZAR": (1_000, 100_000),
}
_DEFAULT_THRESHOLDS = (300, 12_000)
HOURS_PER_YEAR = 2080
MONTHS_PER_YEAR = 12


def annualise(value: float, currency: str) -> tuple[float, str]:
    """Return (annual value, detected period)."""
    hourly_below, monthly_below = _PERIOD_THRESHOLDS.get(currency, _DEFAULT_THRESHOLDS)
    if value < hourly_below:
        return value * HOURS_PER_YEAR, "hourly"
    if value < monthly_below:
        return value * MONTHS_PER_YEAR, "monthly"
    return value, "annual"


def posting_midpoint(posting: Posting, currency: str) -> tuple[float, str] | None:
    """Annualised midpoint of a posting's salary range, or None if it has no usable salary."""
    bounds = [v for v in (posting.salary_min, posting.salary_max) if v is not None and v > 0]
    if not bounds:
        return None
    midpoint = sum(bounds) / len(bounds)
    return annualise(midpoint, currency)


def quartiles(values: list[float]) -> tuple[float, float, float]:
    """(p25, median, p75) using the inclusive method (interpolates between observed values)."""
    if len(values) == 1:
        return values[0], values[0], values[0]
    p25, median, p75 = statistics.quantiles(values, n=4, method="inclusive")
    return p25, median, p75


def remove_outliers(values: list[float]) -> tuple[list[float], int]:
    """Drop values outside Tukey fences (1.5 x IQR). Skipped for small samples."""
    if len(values) < MIN_SALARIES_FOR_OUTLIER_REMOVAL:
        return values, 0
    p25, _, p75 = quartiles(values)
    iqr = p75 - p25
    low, high = p25 - 1.5 * iqr, p75 + 1.5 * iqr
    kept = [v for v in values if low <= v <= high]
    return kept, len(values) - len(kept)


def compute_salary(postings: list[Posting], currency: str) -> SalaryStats:
    with_salary = [p for p in postings if p.salary_min or p.salary_max]
    predicted = [p for p in with_salary if p.salary_is_predicted]
    disclosed = [p for p in with_salary if not p.salary_is_predicted]

    values: list[float] = []
    ids: list[str] = []
    periods: dict[str, int] = {}
    for posting in disclosed:
        result = posting_midpoint(posting, currency)
        if result is None:
            continue
        value, period = result
        values.append(value)
        ids.append(posting.id)
        periods[period] = periods.get(period, 0) + 1

    conversions = [
        f"{n} {period} value(s) annualised (x{HOURS_PER_YEAR if period == 'hourly' else MONTHS_PER_YEAR})"
        for period, n in sorted(periods.items())
        if period != "annual"
    ]

    kept, outliers = remove_outliers(sorted(values))
    band = quartiles(kept) if len(kept) >= MIN_SALARIES_FOR_BAND else None
    return SalaryStats(
        currency=currency,
        postings=len(postings),
        with_salary=len(with_salary),
        predicted_excluded=len(predicted),
        disclosed=len(values),
        disclosure_share=round(len(values) / len(postings), 3) if postings else 0.0,
        used=len(kept),
        outliers_removed=outliers,
        median=round(band[1]) if band else None,
        p25=round(band[0]) if band else None,
        p75=round(band[2]) if band else None,
        minimum=round(min(kept)) if kept else None,
        maximum=round(max(kept)) if kept else None,
        conversions=conversions,
        posting_ids=ids[:5],
    )
