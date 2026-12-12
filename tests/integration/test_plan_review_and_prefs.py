"""Plan-review interrupt (G3) and Store-backed preferences (B1)."""

from langgraph.types import Command

from scout.checkpoint import make_checkpointer, make_store
from scout.graph.builder import build_graph
from scout.graph.nodes.intake import apply_guards
from scout.schemas import HiringRequest, IntakeAssessment, IntakeResult, SearchPlan
from scout.schemas.preferences import UserPreferences
from tests.conftest import FakeLLM, make_context
from tests.integration.test_graph_flow import CLEAR, DONE, PLAN, TOOL_CALL, hiring_request


def test_review_plan_pauses_then_applies_edits(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    config = {"configurable": {"thread_id": "plan-1"}}
    context = make_context(llm, fixture_adzuna, review_plan=True)

    first = graph.invoke({"raw_request": "Software Engineer, Texas"}, config, context=context)
    payload = first["__interrupt__"][0].value
    assert payload["type"] == "plan_review"
    assert payload["plan"]["where"] == "Texas"
    assert graph.get_state(config).next == ("review_plan",)

    final = graph.invoke(
        Command(resume={"action": "edit", "plan": {"where": "Austin, Texas", "max_days_old": 14}}),
        config,
        context=context,
    )
    assert "__interrupt__" not in final
    assert final["search_plan"].where == "Austin, Texas"
    assert final["search_plan"].max_days_old == 14
    assert final["plan_review"].action == "edit"
    assert final["postings"]
    assert "Plan review: edit" in final["brief"].run_notes.searches[0]


def test_review_plan_disabled_skips_the_pause(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "plan-off"}},
        context=make_context(llm, fixture_adzuna, review_plan=False),
    )
    assert "__interrupt__" not in final
    assert final.get("plan_review") is None


def test_preferences_carry_seniority_to_the_next_run(fixture_adzuna):
    store = make_store()
    graph = build_graph(checkpointer=make_checkpointer(), store=store)
    mid = IntakeResult(
        request=hiring_request("Software Engineer", "Texas").model_copy(
            update={"seniority": "mid"}
        ),
        assessment=IntakeAssessment(is_clear=True, ambiguities=[], questions=[], assumptions=[]),
    )
    llm1 = FakeLLM({IntakeResult: [mid], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph.invoke(
        {"raw_request": "Software Engineer, Texas, mid-level"},
        {"configurable": {"thread_id": "prefs-1"}},
        context=make_context(llm1, fixture_adzuna, user_id="recruiter-a"),
    )

    stored = store.get(("users", "recruiter-a", "preferences"), "prefs")
    assert stored is not None and stored.value["seniority"] == "mid"

    llm2 = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    second = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "prefs-2"}},
        context=make_context(llm2, fixture_adzuna, user_id="recruiter-a"),
    )
    assert second["request"].seniority == "mid"
    assert any("remembered" in a for a in second["assessment"].assumptions)


def test_apply_guards_copies_optional_fields_from_preferences():
    request, assessment = apply_guards(
        HiringRequest(
            role="Data Analyst", location="Bangalore", country_code="in",
            seniority=None, work_mode=None, currency=None,
        ),
        IntakeAssessment(is_clear=True, ambiguities=[], questions=[], assumptions=[]),
        rounds_remaining=2,
        prefs=UserPreferences(seniority="senior", work_mode="hybrid", currency="USD"),
    )  # fmt: skip
    assert request.seniority == "senior"
    assert request.work_mode == "hybrid"
    assert request.currency == "USD"
    assert any("USD" in a for a in assessment.assumptions)
