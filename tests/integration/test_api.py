from fastapi.testclient import TestClient

from scout.api.main import create_app
from scout.checkpoint import make_checkpointer, make_store
from scout.graph.builder import build_graph
from scout.schemas import IntakeResult, SearchPlan
from tests.conftest import FakeLLM, make_context
from tests.integration.test_graph_flow import AMBIGUOUS, CLEAR, DONE, PLAN, TOOL_CALL


def make_client(llm, adzuna):
    store = make_store()
    graph = build_graph(checkpointer=make_checkpointer(), store=store)

    def factory(*, review_plan=False, user_id="anonymous"):
        return make_context(llm, adzuna, review_plan=review_plan, user_id=user_id)

    return TestClient(create_app(graph=graph, store=store, context_factory=factory))


def test_health_and_graph():
    client = TestClient(
        create_app(
            graph=build_graph(checkpointer=make_checkpointer()),
            store=make_store(),
            context_factory=lambda **_: None,
        )
    )
    assert client.get("/api/health").json()["ok"] is True
    mermaid = client.get("/api/graph").json()["mermaid"]
    assert "review_plan" in mermaid and "load_preferences" in mermaid


def test_run_clarifies_then_completes(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [AMBIGUOUS, CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    client = make_client(llm, fixture_adzuna)

    started = client.post(
        "/api/runs", json={"request": "Engineer, Texas", "user_id": "ui-1"}
    ).json()
    assert started["status"] == "interrupted"
    assert started["interrupt"]["type"] == "clarification"
    assert "intake" in started["progress"]

    done = client.post(
        f"/api/runs/{started['thread_id']}/resume",
        json={"resume": {"answers": {"q1": "Software"}}},
    ).json()
    assert done["status"] == "completed"
    assert done["brief"]["run_notes"]["questions_asked"][0]["answer"] == "Software"
    assert done["brief_markdown"].startswith("# Talent Market Brief")
    pdf = client.get(f"/api/runs/{started['thread_id']}/brief.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")


def test_review_plan_via_api(fixture_adzuna):
    llm = FakeLLM({IntakeResult: [CLEAR], SearchPlan: [PLAN]}, [TOOL_CALL, DONE])
    client = make_client(llm, fixture_adzuna)
    started = client.post(
        "/api/runs", json={"request": "Software Engineer, Texas", "review_plan": True}
    ).json()
    assert started["status"] == "interrupted"
    assert started["interrupt"]["type"] == "plan_review"

    done = client.post(
        f"/api/runs/{started['thread_id']}/resume",
        json={"resume": {"action": "approve"}},
    ).json()
    assert done["status"] == "completed"
    assert done["brief"]["run_notes"]["searches"][0].startswith("Plan review: approve")


def test_preferences_roundtrip():
    store = make_store()
    client = TestClient(
        create_app(
            graph=build_graph(checkpointer=make_checkpointer(), store=store),
            store=store,
            context_factory=lambda **_: None,
        )
    )
    empty = client.get("/api/preferences/alice").json()
    assert empty["seniority"] is None
    saved = client.put(
        "/api/preferences/alice", json={"seniority": "lead", "currency": "GBP"}
    ).json()
    assert saved["seniority"] == "lead"
    assert client.get("/api/preferences/alice").json()["currency"] == "GBP"
