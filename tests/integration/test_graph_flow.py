"""End-to-end graph runs with a scripted LLM and fixture-backed Adzuna (no network)."""

from langchain_core.messages import AIMessage
from langgraph.types import Command

from scout.checkpoint import make_checkpointer
from scout.graph.builder import build_graph
from scout.schemas import (
    ClarifyingQuestion,
    HiringRequest,
    IntakeAssessment,
    IntakeResult,
    SearchPlan,
)
from tests.conftest import FakeLLM, make_context


def hiring_request(role: str, location: str) -> HiringRequest:
    return HiringRequest(
        role=role,
        location=location,
        country_code="us",
        seniority=None,
        work_mode=None,
        currency=None,
    )


AMBIGUOUS = IntakeResult(
    request=hiring_request("Engineer", "Texas"),
    assessment=IntakeAssessment(
        is_clear=False,
        ambiguities=["Engineer could be software, civil or mechanical"],
        questions=[
            ClarifyingQuestion(id="q1", question="Which engineer?", options=["Software", "Civil"])
        ],
        assumptions=[],
    ),
)
CLEAR = IntakeResult(
    request=hiring_request("Software Engineer", "Texas"),
    assessment=IntakeAssessment(is_clear=True, ambiguities=[], questions=[], assumptions=[]),
)
PLAN = SearchPlan(
    title_variants=["Software Engineer"],
    exclude_terms=[],
    where="Texas",
    country_code="us",
    max_days_old=30,
    target_postings=50,
    rationale="test",
)
TOOL_CALL = AIMessage(
    "", tool_calls=[{"name": "search_jobs", "args": {"query": "Software Engineer"}, "id": "c1"}]
)
DONE = AIMessage("Collected postings.")


def test_ambiguous_request_pauses_and_resumes_on_same_thread(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [AMBIGUOUS, CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    config = {"configurable": {"thread_id": "t1"}}
    context = make_context(llm, fixture_adzuna)

    first = graph.invoke({"raw_request": "Engineer, Texas"}, config, context=context)

    interrupt = first["__interrupt__"][0].value
    assert interrupt["type"] == "clarification"
    assert [q["id"] for q in interrupt["questions"]] == ["q1"]
    assert graph.get_state(config).next == ("clarify",)

    final = graph.invoke(Command(resume={"answers": {"q1": "Software"}}), config, context=context)

    assert "__interrupt__" not in final
    assert final["clarifications"][0].answer == "Software"
    assert final["request"].role == "Software Engineer"
    assert 0 < len(final["postings"]) < 50  # fixture has 50 results incl. multi-city repeats
    assert final["brief"].run_notes.questions_asked[0].answer == "Software"
    assert "Which engineer?" in final["brief_markdown"]
    assert final["messages"] == []  # fetch loop messages cleared after collection


def test_clear_request_skips_the_pause(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    config = {"configurable": {"thread_id": "t2"}}

    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        config,
        context=make_context(llm, fixture_adzuna),
    )

    assert "__interrupt__" not in final
    assert final.get("clarifications", []) == []
    assert final["postings"]
