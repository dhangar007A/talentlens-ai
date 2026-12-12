"""Decision #2 (broaden + retry) and Send fan-out, offline."""

import httpx
from langchain_core.messages import AIMessage

from scout.checkpoint import make_checkpointer
from scout.config import BATCH_SIZE, MAX_FETCH_RETRIES
from scout.graph.builder import build_graph
from scout.schemas import BroadenedSearch, HiringRequest, IntakeAssessment, IntakeResult, SearchPlan
from scout.schemas.analysis import BatchExtraction, PostingExtraction
from tests.conftest import FakeLLM, load_fixture, make_adzuna, make_context

CLEAR = IntakeResult(
    request=HiringRequest(
        role="Software Engineer", location="Austin", country_code="us",
        seniority=None, work_mode=None, currency=None,
    ),
    assessment=IntakeAssessment(is_clear=True, ambiguities=[], questions=[], assumptions=[]),
)  # fmt: skip
PLAN = SearchPlan(
    title_variants=["Software Engineer"], exclude_terms=[], where="Austin", country_code="us",
    max_days_old=30, target_postings=100, rationale="test",
)  # fmt: skip
SEARCH = AIMessage(
    "", tool_calls=[{"name": "search_jobs", "args": {"query": "Software Engineer"}, "id": "c"}]
)
DONE = AIMessage("done")


def extraction_for_all(ids: list[str]) -> BatchExtraction:
    return BatchExtraction(
        extractions=[
            PostingExtraction(
                posting_id=i, is_relevant=True, skills=["Python"], seniority=None, work_mode=None
            )
            for i in ids
        ]
    )


def empty_adzuna():
    return make_adzuna(
        lambda r: httpx.Response(200, json={"count": 0, "mean": None, "results": []})
    )


def test_too_few_postings_broadens_twice_then_continues_with_warning():
    broaden = BroadenedSearch(
        where="Texas", extra_title_variants=["Software Developer"], rationale="r"
    )
    broaden2 = BroadenedSearch(where="", extra_title_variants=[], rationale="r")
    llm = FakeLLM(
        {IntakeResult: [CLEAR], SearchPlan: [PLAN], BroadenedSearch: [broaden, broaden2]},
        [SEARCH, DONE] * (MAX_FETCH_RETRIES + 1),
    )
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Austin"},
        {"configurable": {"thread_id": "few"}},
        context=make_context(llm, empty_adzuna()),
    )

    assert final["fetch_attempt"] == MAX_FETCH_RETRIES
    assert final["search_plan"].where == ""
    assert final["search_plan"].max_days_old == 90
    assert "Software Developer" in final["search_plan"].title_variants
    assert len(final["search_adjustments"]) == 2
    assert any("Only 0 relevant postings" in w for w in final["warnings"])
    assert final["stats"].demand.relevant_postings == 0
    assert final["stats"].salary.median is None


def test_enough_postings_skips_broadening_and_batches_in_parallel():
    data = load_fixture("software_engineer_texas")
    ids_seen: list[list[str]] = []

    class RecordingLLM(FakeLLM):
        def structured(self, schema):
            if schema is BatchExtraction:
                from langchain_core.runnables import RunnableLambda

                def run(messages):
                    import json

                    payload = json.loads(messages[-1].content)
                    ids = [p["posting_id"] for p in payload["postings"]]
                    ids_seen.append(ids)
                    return extraction_for_all(ids)

                return RunnableLambda(run)
            return super().structured(schema)

    # 120 distinct postings across 3 pages so the batch count is > 1.
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.path.rstrip("/").split("/")[-1])
        results = [
            {
                **r,
                "id": f"{page}-{i}",
                "title": f"Software Engineer {page}-{i}",
                "company": {"display_name": f"Co{i}"},
            }
            for i, r in enumerate(data["results"])
        ]
        return httpx.Response(200, json={"count": 150, "mean": 120000, "results": results})

    search_3_pages = AIMessage(
        "",
        tool_calls=[
            {"name": "search_jobs", "args": {"query": "Software Engineer", "pages": 3}, "id": "c"}
        ],
    )
    llm = RecordingLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [search_3_pages, DONE])
    graph = build_graph(checkpointer=make_checkpointer())
    final = graph.invoke(
        {"raw_request": "Software Engineer, Austin"},
        {"configurable": {"thread_id": "many"}},
        context=make_context(llm, make_adzuna(handler)),
    )

    n = len(final["postings"])
    assert n == 150
    assert final.get("search_adjustments", []) == []
    assert len(ids_seen) == -(-n // BATCH_SIZE)  # ceil
    assert sorted(i for batch in ids_seen for i in batch) == sorted(p.id for p in final["postings"])
    assert final["stats"].skills.top_skills[0].name == "Python"
    assert final["stats"].skills.top_skills[0].count == n
    assert final["market_baseline"].total_count == 150
