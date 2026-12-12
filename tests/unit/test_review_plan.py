from scout.graph.nodes.review_plan import parse_plan_resume
from scout.graph.routing import route_after_plan
from scout.schemas import HiringRequest, SearchPlan
from tests.conftest import FakeLLM, make_context


def test_parse_plan_resume_approve_shapes():
    assert parse_plan_resume({"action": "approve"}) == ("approve", {})
    assert parse_plan_resume("approve") == ("approve", {})
    assert parse_plan_resume(None) == ("approve", {})


def test_parse_plan_resume_edit_filters_country_and_splits_titles():
    action, edits = parse_plan_resume(
        {
            "action": "edit",
            "plan": {
                "where": "Austin",
                "title_variants": "Software Engineer, Software Developer",
                "country_code": "gb",
                "max_days_old": 60,
            },
        }
    )
    assert action == "edit"
    assert edits["where"] == "Austin"
    assert edits["title_variants"] == ["Software Engineer", "Software Developer"]
    assert edits["max_days_old"] == 60
    assert "country_code" not in edits


class _Runtime:
    def __init__(self, context):
        self.context = context


def test_route_after_plan_respects_context_flag(fixture_adzuna):
    llm = FakeLLM({}, [])
    off = _Runtime(make_context(llm, fixture_adzuna, review_plan=False))
    on = _Runtime(make_context(llm, fixture_adzuna, review_plan=True))
    state = {
        "search_plan": SearchPlan(
            title_variants=["x"], exclude_terms=[], where="Austin", country_code="us",
            max_days_old=30, target_postings=50, rationale="",
        ),
        "request": HiringRequest(
            role="x", location="Austin", country_code="us", seniority=None, work_mode=None, currency=None
        ),
    }  # fmt: skip
    assert route_after_plan(state, off) == "fetch_agent"
    assert route_after_plan(state, on) == "review_plan"
