"""SPEC S6: every failure path ends with a brief or a clean reject — never a crash."""

import httpx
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
from tests.conftest import FakeLLM, make_adzuna, make_context
from tests.integration.test_graph_flow import (
    AMBIGUOUS,
    CLEAR,
    DONE,
    PLAN,
    TOOL_CALL,
    hiring_request,
)

QUESTION = ClarifyingQuestion(
    id="q1", question="Which country should we search?", options=["UK", "US", "India"]
)


def invoke_until_done(graph, payload, config, context, resumes: list):
    result = graph.invoke(payload, config, context=context)
    for resume in resumes:
        assert "__interrupt__" in result
        result = graph.invoke(Command(resume=resume), config, context=context)
    return result


def test_vague_answers_twice_then_proceeds_with_assumptions(fixture_adzuna):
    assumed = IntakeResult(
        request=hiring_request("Software Engineer", "Texas"),
        assessment=IntakeAssessment(
            is_clear=True,
            ambiguities=[],
            questions=[],
            assumptions=["Interpreted 'engineer' as Software Engineer after two vague answers"],
        ),
    )
    llm = FakeLLM(
        {IntakeResult: [AMBIGUOUS, AMBIGUOUS, assumed], SearchPlan: [PLAN]}, [TOOL_CALL, DONE]
    )
    graph = build_graph(checkpointer=make_checkpointer())
    config = {"configurable": {"thread_id": "vague"}}
    final = invoke_until_done(
        graph,
        {"raw_request": "Engineer, Texas"},
        config,
        make_context(llm, fixture_adzuna),
        [{"answers": {"q1": "not sure"}}, {"answers": {"q1": "whatever"}}],
    )

    assert "__interrupt__" not in final
    assert final["clarify_rounds"] == 2
    assert [qa.answer for qa in final["clarifications"]] == ["not sure", "whatever"]
    assert final["request"].role == "Software Engineer"
    assert any("vague" in a.lower() for a in final["assessment"].assumptions)
    assert final["brief"] is not None
    assert "not sure" in final["brief_markdown"]


def test_unsupported_country_rejects_after_clarify_rounds():
    dubai = IntakeResult(
        request=HiringRequest(
            role="Engineer", location="Dubai", country_code=None,
            seniority=None, work_mode=None, currency=None,
        ),
        assessment=IntakeAssessment(
            is_clear=False,
            ambiguities=["Dubai is not in an Adzuna country"],
            questions=[QUESTION],
            assumptions=[],
        ),
    )  # fmt: skip
    still_dubai = dubai.model_copy(deep=True)
    gave_up = IntakeResult(
        request=dubai.request,
        assessment=IntakeAssessment(
            is_clear=True, ambiguities=[], questions=[], assumptions=["No supported country given"]
        ),
    )
    llm = FakeLLM({IntakeResult: [dubai, still_dubai, gave_up]}, [])
    graph = build_graph(checkpointer=make_checkpointer())
    config = {"configurable": {"thread_id": "dubai"}}
    # no Adzuna calls should happen
    final = invoke_until_done(
        graph,
        {"raw_request": "Engineer, Dubai"},
        config,
        make_context(llm, make_adzuna(lambda r: httpx.Response(500))),
        [{"answers": {"q1": "Dubai"}}, {"answers": {"q1": "UAE"}}],
    )

    assert "__interrupt__" not in final
    assert "No brief produced" in final["brief_markdown"]
    assert any("not in a country" in w for w in final["warnings"])
    assert final.get("postings", []) == []
    assert final.get("search_plan") is None


def test_gibberish_request_when_intake_llm_fails():
    class BrokenIntake(FakeLLM):
        def structured(self, schema):
            from langchain_core.runnables import RunnableLambda

            if schema is IntakeResult:
                return RunnableLambda(lambda _: (_ for _ in ()).throw(ValueError("malformed")))
            return super().structured(schema)

    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "asdf qwer zxcv"},
        {"configurable": {"thread_id": "gibberish"}},
        context=make_context(BrokenIntake({}, []), make_adzuna(lambda r: httpx.Response(500))),
    )
    assert "No brief produced" in final["brief_markdown"]
    assert any("could not parse" in w for w in final["warnings"])


def test_auth_error_skips_broadening_and_still_writes_a_brief():
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "auth"}},
        context=make_context(llm, make_adzuna(lambda r: httpx.Response(401))),
    )
    assert final["fetch_attempt"] == 0
    assert final["brief"] is not None
    assert any("AdzunaAuthError" in (r.error or "") for r in final["fetch_log"])
    assert any("AdzunaAuthError" in w for w in final["warnings"])
    assert "0 relevant" in final["brief"].summary or final["stats"].demand.relevant_postings == 0


def test_persistent_429_skips_broadening_and_still_writes_a_brief():
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "429"}},
        context=make_context(llm, make_adzuna(lambda r: httpx.Response(429))),
    )
    assert final["fetch_attempt"] == 0  # did not burn retries on the same 429
    assert any("AdzunaRateLimitError" in (r.error or "") for r in final["fetch_log"])
    assert final["brief"] is not None
    assert final["brief"].hiring_outlook.confidence == "Low"


def test_zero_postings_brief_is_honest_and_low_confidence():
    from scout.config import MAX_FETCH_RETRIES
    from scout.schemas import BroadenedSearch

    empty = make_adzuna(
        lambda r: httpx.Response(200, json={"count": 0, "mean": None, "results": []})
    )
    widen = BroadenedSearch(where="", extra_title_variants=[], rationale="go nationwide")
    llm = FakeLLM(
        {IntakeResult: [CLEAR], SearchPlan: [PLAN], BroadenedSearch: [widen, widen]},
        [TOOL_CALL, DONE] * (MAX_FETCH_RETRIES + 1),
    )
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "zero"}},
        context=make_context(llm, empty),
    )
    assert final["stats"].demand.relevant_postings == 0
    assert final["fetch_attempt"] == MAX_FETCH_RETRIES
    assert final["brief"].hiring_outlook.rating == "Competitive"
    assert final["brief"].hiring_outlook.confidence == "Low"
    assert final["brief"].recommendations.salary_band is None
    assert "No relevant" in final["brief"].summary


def test_analyse_and_brief_llm_failures_fall_back_to_templates(fixture_adzuna):
    class Flaky(FakeLLM):
        def structured(self, schema):
            from langchain_core.runnables import RunnableLambda

            from scout.schemas.analysis import BatchExtraction
            from scout.schemas.brief import BriefDraft

            if schema in (BatchExtraction, BriefDraft):
                return RunnableLambda(
                    lambda _: (_ for _ in ()).throw(RuntimeError("malformed JSON"))
                )
            return super().structured(schema)

    llm = Flaky({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Texas"},
        {"configurable": {"thread_id": "flaky"}},
        context=make_context(llm, fixture_adzuna),
    )
    assert final["brief"] is not None
    assert any(
        "malformed" in (b.error or "").lower() or "RuntimeError" in (b.error or "")
        for b in final["batch_results"]
    )
    assert any("write_brief" in w for w in final["warnings"])
    assert final["brief"].insights  # template facts from evidence
    assert final["brief_draft"] is None
