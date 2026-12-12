import httpx
import pytest

from scout.tools.adzuna_client import (
    AdzunaAuthError,
    AdzunaBudgetExceeded,
    AdzunaRateLimitError,
)
from tests.conftest import load_fixture, make_adzuna


def test_parses_postings_and_flags_predicted_salary():
    data = load_fixture("software_engineer_texas")
    client = make_adzuna(lambda r: httpx.Response(200, json=data))
    page = client.search("us", title_only="software engineer", where="Texas")
    assert page.total_count == data["count"]
    assert len(page.postings) == len(data["results"])
    predicted = [p for p in page.postings if p.salary_is_predicted]
    assert predicted and all(p.salary_min is not None for p in predicted)


def test_redacts_credentials_from_response():
    body = '{"count": 1, "results": [{"id": 1, "title": "X", "redirect_url": "https://a?utm_source=test-id"}]}'
    client = make_adzuna(lambda r: httpx.Response(200, text=body))
    page = client.search("us", what="x")
    assert "test-id" not in page.postings[0].url


def test_retries_rate_limit_then_succeeds():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"count": 0, "results": []})

    client = make_adzuna(handler)
    assert client.search("us", what="x").total_count == 0
    assert calls["n"] == 2


def test_gives_up_after_repeated_rate_limits():
    client = make_adzuna(lambda r: httpx.Response(429))
    with pytest.raises(AdzunaRateLimitError):
        client.search("us", what="x")


def test_auth_error_is_not_retried():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401)

    with pytest.raises(AdzunaAuthError):
        make_adzuna(handler).search("us", what="x")
    assert calls["n"] == 1


def test_server_error_is_retried_then_raised_as_upstream_error():
    from scout.tools.adzuna_client import AdzunaUpstreamError

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, text="unavailable")

    with pytest.raises(AdzunaUpstreamError, match="503"):
        make_adzuna(handler).search("us", what="x")
    assert calls["n"] == 3


def test_timeout_is_retried_then_raised_as_upstream_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    from scout.tools.adzuna_client import AdzunaUpstreamError

    with pytest.raises(AdzunaUpstreamError):
        make_adzuna(handler).search("us", what="x")


def test_budget_blocks_extra_requests():
    client = make_adzuna(
        lambda r: httpx.Response(200, json={"count": 0, "results": []}), max_requests=1
    )
    client.search("us", what="x")
    with pytest.raises(AdzunaBudgetExceeded):
        client.search("us", what="y")


def test_identical_requests_in_a_run_are_served_once():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"count": 1, "results": []})

    client = make_adzuna(handler)
    client.search("us", what="x")
    client.search("us", what="x")
    assert calls["n"] == 1 and client.requests_made == 1


def test_reserve_keeps_requests_back():
    client = make_adzuna(
        lambda r: httpx.Response(200, json={"count": 0, "results": []}), max_requests=2
    )
    client.search("us", what="a", reserve=1)
    with pytest.raises(AdzunaBudgetExceeded):
        client.search("us", what="b", reserve=1)
    client.search("us", what="baseline")  # the reserved request
    assert client.requests_left == 0


def test_cache_hit_does_not_spend_budget(tmp_path):
    client = make_adzuna(
        lambda r: httpx.Response(200, json={"count": 3, "results": []}),
        max_requests=1,
        cache_dir=tmp_path,
    )
    client.search("us", what="x")
    assert client.search("us", what="x").total_count == 3
    assert client.requests_made == 1
