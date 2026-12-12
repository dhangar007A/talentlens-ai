import pytest
from langgraph.types import Send

from scout.config import BATCH_SIZE, MAX_FETCH_RETRIES, MIN_POSTINGS
from scout.graph.nodes.coverage import apply_broadening, default_broadening
from scout.graph.routing import fan_out_batches, route_after_coverage
from scout.schemas import BroadenedSearch, FetchRecord, HiringRequest, Posting, SearchPlan

PLAN = SearchPlan(
    title_variants=["Data Analyst"], exclude_terms=[], where="Leeds, West Yorkshire",
    country_code="gb", max_days_old=30, target_postings=100, rationale="",
)  # fmt: skip


def postings(n: int) -> list[Posting]:
    return [Posting(id=str(i), title="Data Analyst") for i in range(n)]


def failed(error: str) -> FetchRecord:
    return FetchRecord(
        attempt=0,
        query="q",
        where="x",
        country_code="gb",
        max_days_old=30,
        pages_requested=1,
        error=error,
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ({"postings": postings(MIN_POSTINGS), "fetch_attempt": 0}, "prepare_analysis"),
        ({"postings": postings(MIN_POSTINGS - 1), "fetch_attempt": 0}, "broaden_search"),
        ({"postings": postings(3), "fetch_attempt": MAX_FETCH_RETRIES - 1}, "broaden_search"),
        ({"postings": postings(3), "fetch_attempt": MAX_FETCH_RETRIES}, "prepare_analysis"),
        ({"postings": [], "fetch_log": [failed("AdzunaAuthError: bad key")]}, "prepare_analysis"),
        (
            {"postings": [], "fetch_log": [failed("AdzunaBudgetExceeded: used up")]},
            "prepare_analysis",
        ),
        ({"postings": [], "fetch_log": [failed("AdzunaRateLimitError: 429")]}, "prepare_analysis"),
        (
            {"postings": [], "fetch_log": [failed("AdzunaUpstreamError: HTTP 503")]},
            "prepare_analysis",
        ),
    ],
)
def test_route_after_coverage(state, expected):
    assert route_after_coverage(state) == expected


def test_fan_out_sends_one_batch_per_chunk():
    request = HiringRequest(
        role="Data Analyst",
        location="Leeds",
        country_code="gb",
        seniority=None,
        work_mode=None,
        currency=None,
    )
    sends = fan_out_batches({"postings": postings(BATCH_SIZE * 2 + 1), "request": request})
    assert [len(s.arg["batch"]) for s in sends] == [BATCH_SIZE, BATCH_SIZE, 1]
    assert all(isinstance(s, Send) and s.node == "analyse_batch" for s in sends)
    assert [s.arg["batch_index"] for s in sends] == [0, 1, 2]


def test_fan_out_with_no_postings_goes_straight_to_merge():
    assert fan_out_batches({"postings": []}) == "merge_analysis"


def test_default_broadening_drops_most_specific_location_part():
    assert default_broadening(PLAN).where == "West Yorkshire"
    assert default_broadening(PLAN.model_copy(update={"where": "Leeds"})).where == ""


def test_apply_broadening_widens_window_and_filters_variants():
    change = BroadenedSearch(
        where="West Yorkshire",
        extra_title_variants=["Analyst", "data analyst", "Insight Analyst"],
        rationale="",
    )
    new = apply_broadening(PLAN, change, attempt=1)
    assert new.where == "West Yorkshire"
    assert new.max_days_old == 60
    assert new.title_variants == ["Data Analyst", "Insight Analyst"]  # no single word, no duplicate
    assert apply_broadening(new, change, attempt=2).max_days_old == 90
