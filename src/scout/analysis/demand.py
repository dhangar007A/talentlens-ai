"""Demand and volume statistics, plus the raw signals used for the hiring outlook."""

import statistics
from collections import defaultdict
from datetime import datetime

from scout.schemas.analysis import (
    CountShare,
    DemandStats,
    MarketBaseline,
    OutlookSignals,
    PostingExtraction,
)
from scout.schemas.posting import FetchRecord, Posting

TOP_EMPLOYERS = 5
SENIOR_LEVELS = {"senior", "lead", "executive"}


def _count_shares(
    values: dict[str, list[str]], base: int, limit: int | None = None
) -> list[CountShare]:
    ranked = sorted(values.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [
        CountShare(
            name=name,
            count=len(ids),
            share=round(len(ids) / base, 3) if base else 0.0,
            posting_ids=ids[:5],
        )
        for name, ids in ranked[:limit]
    ]


def compute_demand(
    postings: list[Posting],
    extractions: dict[str, PostingExtraction],
    *,
    excluded_irrelevant: int,
    fetch_log: list[FetchRecord],
    date_window_days: int,
    now: datetime,
) -> DemandStats:
    n = len(postings)
    ages = [(now - p.created).total_seconds() / 86_400 for p in postings if p.created]
    last_7 = sum(a <= 7 for a in ages)
    last_14 = sum(a <= 14 for a in ages)

    employers: defaultdict[str, list[str]] = defaultdict(list)
    for p in postings:
        if p.company:
            employers[p.company].append(p.id)
    top_employers = _count_shares(employers, n, TOP_EMPLOYERS)

    seniority: defaultdict[str, list[str]] = defaultdict(list)
    work_mode: defaultdict[str, list[str]] = defaultdict(list)
    for p in postings:
        e = extractions.get(p.id)
        if e and e.seniority:
            seniority[e.seniority].append(p.id)
        if e and e.work_mode:
            work_mode[e.work_mode].append(p.id)

    return DemandStats(
        relevant_postings=n,
        excluded_irrelevant=excluded_irrelevant,
        adzuna_total_ads=main_query_record(fetch_log).total_count if fetch_log else None,
        date_window_days=date_window_days,
        posted_last_7d=last_7,
        posted_last_14d=last_14,
        share_last_7d=round(last_7 / len(ages), 3) if ages else 0.0,
        median_age_days=round(statistics.median(ages), 1) if ages else None,
        unique_employers=len(employers),
        top_employers=top_employers,
        top5_employer_share=round(sum(e.count for e in top_employers) / n, 3) if n else 0.0,
        multi_city_postings=sum(len(p.cities) > 1 for p in postings),
        seniority_mix=_count_shares(seniority, sum(len(v) for v in seniority.values())),
        work_mode_mix=_count_shares(work_mode, sum(len(v) for v in work_mode.values())),
    )


def main_query_record(fetch_log: list[FetchRecord]) -> FetchRecord:
    """The successful search with the most matching ads in the latest attempt: the role's market size."""
    latest = max(r.attempt for r in fetch_log)
    candidates = [r for r in fetch_log if r.attempt == latest and r.total_count is not None]
    candidates = candidates or [r for r in fetch_log if r.total_count is not None] or fetch_log
    return max(candidates, key=lambda r: r.total_count or 0)


def compute_signals(
    demand: DemandStats,
    fetch_log: list[FetchRecord],
    baseline: MarketBaseline | None,
) -> OutlookSignals:
    main = main_query_record(fetch_log) if fetch_log else None
    role_total = main.total_count if main else None
    role_mean = main.mean_salary if main else None
    base_total = baseline.total_count if baseline else None
    base_mean = baseline.mean_salary if baseline else None

    stated = sum(s.count for s in demand.seniority_mix)
    senior = sum(s.count for s in demand.seniority_mix if s.name in SENIOR_LEVELS)
    return OutlookSignals(
        role_total_ads=role_total,
        baseline_total_ads=base_total,
        demand_share=round(role_total / base_total, 4) if role_total and base_total else None,
        role_mean_salary=role_mean,
        baseline_mean_salary=base_mean,
        pay_premium=round(role_mean / base_mean, 2) if role_mean and base_mean else None,
        share_last_7d=demand.share_last_7d,
        senior_share=round(senior / stated, 3) if stated else None,
    )
