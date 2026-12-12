import pytest

from scout.analysis.salary import annualise, compute_salary, quartiles, remove_outliers
from scout.schemas import Posting


def p(id_: str, lo: float | None, hi: float | None = None, predicted: bool = False) -> Posting:
    return Posting(
        id=id_, title="Data Analyst", salary_min=lo, salary_max=hi, salary_is_predicted=predicted
    )


@pytest.mark.parametrize(
    ("value", "currency", "expected"),
    [
        (50, "USD", (104_000, "hourly")),
        (8_000, "USD", (96_000, "monthly")),
        (120_000, "USD", (120_000, "annual")),
        (60_000, "INR", (720_000, "monthly")),
        (900_000, "INR", (900_000, "annual")),
        (500, "INR", (1_040_000, "hourly")),
    ],
)
def test_annualise(value, currency, expected):
    assert annualise(value, currency) == expected


def test_predicted_salaries_are_excluded_from_disclosure_and_band():
    postings = [p(str(i), 100_000 + i * 1000, 120_000 + i * 1000) for i in range(6)]
    postings += [p(f"x{i}", 500_000, 600_000, predicted=True) for i in range(10)]
    stats = compute_salary(postings, "USD")
    assert stats.predicted_excluded == 10
    assert stats.disclosed == 6
    assert stats.disclosure_share == round(6 / 16, 3)
    assert stats.maximum < 500_000


def test_min_equals_max_is_a_point_value_and_missing_max_uses_min():
    stats = compute_salary([p("1", 90_000, 90_000), p("2", 100_000, None)], "USD")
    assert stats.disclosed == 2
    assert (stats.minimum, stats.maximum) == (90_000, 100_000)


def test_mixed_periods_are_annualised_and_reported():
    postings = [p("h", 50, 60), p("m", 9_000, 9_000)] + [p(str(i), 110_000) for i in range(4)]
    stats = compute_salary(postings, "USD")
    assert stats.median == 110_000
    assert any("hourly" in c for c in stats.conversions)
    assert any("monthly" in c for c in stats.conversions)


def test_band_needs_five_salaries():
    stats = compute_salary([p(str(i), 100_000) for i in range(4)], "USD")
    assert stats.median is None and stats.p25 is None
    assert stats.disclosed == 4


def test_no_postings_and_no_salaries():
    empty = compute_salary([], "INR")
    assert empty.disclosure_share == 0.0 and empty.median is None
    none = compute_salary([p("1", None), p("2", 0)], "INR")
    assert none.with_salary == 0 and none.disclosed == 0


def test_outliers_removed_only_for_larger_samples():
    values = [100.0, 102, 104, 106, 108, 110, 112, 1_000]
    kept, removed = remove_outliers(values)
    assert removed == 1 and 1_000 not in kept
    assert remove_outliers(values[:5] + [1_000]) == (values[:5] + [1_000], 0)


def test_quartiles_inclusive():
    assert quartiles([1.0, 2, 3, 4, 5]) == (2, 3, 4)
    assert quartiles([7.0]) == (7, 7, 7)
