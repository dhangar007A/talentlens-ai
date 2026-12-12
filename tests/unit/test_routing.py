import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from scout.config import MAX_CLARIFY_ROUNDS, MAX_TOOL_CALLS_PER_ATTEMPT
from scout.graph.routing import route_after_intake, route_fetch_loop
from scout.schemas import ClarifyingQuestion, HiringRequest, IntakeAssessment

QUESTION = ClarifyingQuestion(id="q1", question="Which engineer?", options=["Software", "Civil"])


def request(role="Software Engineer", country="us") -> HiringRequest:
    return HiringRequest(
        role=role,
        location="Austin",
        country_code=country,
        seniority=None,
        work_mode=None,
        currency=None,
    )


def assessment(clear: bool, questions=(QUESTION,)) -> IntakeAssessment:
    return IntakeAssessment(
        is_clear=clear, ambiguities=[], questions=list(questions), assumptions=[]
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ({"request": request(), "assessment": assessment(True, ())}, "plan_search"),
        ({"request": request(), "assessment": assessment(False), "clarify_rounds": 0}, "clarify"),
        (
            {
                "request": request(),
                "assessment": assessment(False),
                "clarify_rounds": MAX_CLARIFY_ROUNDS,
            },
            "plan_search",
        ),
        ({"request": request(country=None), "assessment": assessment(True, ())}, "reject_request"),
        ({"request": request(role=" "), "assessment": assessment(True, ())}, "reject_request"),
        ({"request": None, "assessment": None}, "reject_request"),
    ],
)
def test_route_after_intake(state, expected):
    assert route_after_intake(state) == expected


def tool_call(i: int) -> dict:
    return {"name": "search_jobs", "args": {"query": "x"}, "id": f"c{i}"}


def test_fetch_loop_runs_tools_when_model_calls_them():
    state = {"messages": [HumanMessage("go"), AIMessage("", tool_calls=[tool_call(0)])]}
    assert route_fetch_loop(state) == "tools"


def test_fetch_loop_stops_when_model_is_done():
    state = {"messages": [HumanMessage("go"), AIMessage("collected 50 postings")]}
    assert route_fetch_loop(state) == "collect_postings"


def test_fetch_loop_stops_at_tool_call_budget():
    messages = [HumanMessage("go")]
    for i in range(MAX_TOOL_CALLS_PER_ATTEMPT):
        messages += [
            AIMessage("", tool_calls=[tool_call(i)]),
            ToolMessage("ok", tool_call_id=f"c{i}"),
        ]
    messages.append(AIMessage("", tool_calls=[tool_call(99)]))
    assert route_fetch_loop({"messages": messages}) == "collect_postings"
