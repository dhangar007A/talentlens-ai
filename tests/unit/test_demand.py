from datetime import UTC, datetime, timedelta

from scout.analysis.demand import compute_demand, compute_signals, main_query_record
from scout.schemas import FetchRecord, Posting
from scout.schemas.analysis import MarketBaseline, PostingExtraction

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def posting(id_: str, company: str | None, days_old: float, cities=("Austin",)) -> Posting:
    return Posting(
        id=id_,
        title="Data Analyst",
        company=company,
        created=NOW - timedelta(days=days_old),
        cities=list(cities),
    )


def record(attempt: int, total: int | None, mean: float | None = None, query="q") -> FetchRecord:
    return FetchRecord(
        attempt=attempt, query=query, where="Austin", country_code="us", max_days_old=30,
        pages_requested=1, total_count=total, mean_salary=mean,
    )  # fmt: skip


def extraction(id_: str, seniority=None) -> PostingExtraction:
    return PostingExtraction(
        posting_id=id_, is_relevant=True, skills=[], seniority=seniority, work_mode=None
    )


def test_demand_counts_recency_and_employers():
    postings = [
        posting("1", "Acme", 1),
        posting("2", "Acme", 3, cities=("Austin", "Dallas")),
        posting("3", "Beta", 10),
        posting("4", None, 20),
    ]
    extractions = {"1": extraction("1", "senior"), "2": extraction("2", "mid")}
    d = compute_demand(
        postings,
        extractions,
        excluded_irrelevant=2,
        fetch_log=[record(0, 120)],
        date_window_days=30,
        now=NOW,
    )
    assert d.relevant_postings == 4 and d.excluded_irrelevant == 2
    assert (d.posted_last_7d, d.posted_last_14d) == (2, 3)
    assert d.share_last_7d == 0.5
    assert d.top_employers[0].name == "Acme" and d.top_employers[0].count == 2
    assert d.top_employers[0].share == 0.5
    assert d.unique_employers == 2
    assert d.multi_city_postings == 1
    assert d.adzuna_total_ads == 120
    assert {s.name for s in d.seniority_mix} == {"senior", "mid"}


def test_demand_handles_no_postings():
    d = compute_demand([], {}, excluded_irrelevant=0, fetch_log=[], date_window_days=30, now=NOW)
    assert d.relevant_postings == 0 and d.median_age_days is None and d.adzuna_total_ads is None


def test_main_query_is_largest_total_in_latest_attempt():
    log = [
        record(0, 900, query="old"),
        record(1, 40, query="a"),
        record(1, 300, 80_000, query="b"),
        record(1, None),
    ]
    assert main_query_record(log).query == "b"


def test_signals_ratios():
    d = compute_demand(
        [posting("1", "A", 1)], {"1": extraction("1", "senior")},
        excluded_irrelevant=0, fetch_log=[record(0, 200, 100_000)], date_window_days=30, now=NOW,
    )  # fmt: skip
    baseline = MarketBaseline(
        where="Austin", max_days_old=30, total_count=10_000, mean_salary=80_000
    )
    s = compute_signals(d, [record(0, 200, 100_000)], baseline)
    assert s.demand_share == 0.02
    assert s.pay_premium == 1.25
    assert s.senior_share == 1.0


def test_signals_without_baseline():
    d = compute_demand([], {}, excluded_irrelevant=0, fetch_log=[], date_window_days=30, now=NOW)
    s = compute_signals(d, [], None)
    assert s.demand_share is None and s.pay_premium is None and s.senior_share is None
