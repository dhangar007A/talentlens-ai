"""Adzuna search API client: retries, rate limiting, per-run request budget and a dev disk cache."""

import hashlib
import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from scout.schemas.posting import Posting

logger = logging.getLogger(__name__)

BASE_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


class AdzunaError(Exception):
    """Base class for Adzuna failures."""


class AdzunaAuthError(AdzunaError):
    """Bad app_id/app_key. Retrying will not help."""


class AdzunaRateLimitError(AdzunaError):
    """HTTP 429."""


class AdzunaUpstreamError(AdzunaError):
    """5xx, timeouts and network errors."""


class AdzunaBadRequestError(AdzunaError):
    """4xx other than auth/rate limit, e.g. unknown parameter values."""


class AdzunaBudgetExceeded(AdzunaError):
    """The per-run request budget is used up."""


@dataclass
class SearchPage:
    postings: list[Posting]
    total_count: int
    mean_salary: float | None


class _RateLimiter:
    """Sliding window: at most `max_calls` requests per `period_s` (Adzuna free tier: 25/min)."""

    def __init__(self, max_calls: int = 20, period_s: float = 60.0) -> None:
        self.max_calls = max_calls
        self.period_s = period_s
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            while self._calls and now - self._calls[0] > self.period_s:
                self._calls.popleft()
            if len(self._calls) >= self.max_calls:
                time.sleep(self.period_s - (now - self._calls[0]))
            self._calls.append(time.monotonic())


class AdzunaClient:
    def __init__(
        self,
        app_id: str,
        app_key: str,
        *,
        max_requests: int = 12,
        timeout_s: float = 20.0,
        cache_dir: Path | None = None,
        transport: httpx.BaseTransport | None = None,
        retry_wait_s: float = 1.0,
    ) -> None:
        self._app_id = app_id
        self._app_key = app_key
        self.max_requests = max_requests
        self.requests_made = 0
        self.cache_dir = cache_dir
        self._http = httpx.Client(timeout=timeout_s, transport=transport)
        self._limiter = _RateLimiter()
        self._budget_lock = threading.Lock()
        self._retry_wait_s = retry_wait_s
        self._memo: dict[str, dict] = {}  # identical requests within one run are served once

    @property
    def requests_left(self) -> int:
        return max(0, self.max_requests - self.requests_made)

    def search(
        self,
        country: str,
        *,
        what: str | None = None,
        title_only: str | None = None,
        what_exclude: str | None = None,
        where: str | None = None,
        max_days_old: int = 30,
        page: int = 1,
        results_per_page: int = 50,
        sort_by: str = "date",
        reserve: int = 0,
    ) -> SearchPage:
        """Search one page. `reserve` keeps that many budget requests back for later calls."""
        params: dict[str, Any] = {
            "what": what,
            "title_only": title_only,
            "what_exclude": what_exclude,
            "where": where,
            "max_days_old": max_days_old,
            "results_per_page": results_per_page,
            "sort_by": sort_by,
        }
        params = {k: v for k, v in params.items() if v not in (None, "")}
        query_label = title_only or what or ""
        data = self._get_json(country, page, params, reserve)
        return SearchPage(
            postings=[_to_posting(r, query_label) for r in data.get("results", [])],
            total_count=int(data.get("count") or 0),
            mean_salary=data.get("mean"),
        )

    def _get_json(self, country: str, page: int, params: dict[str, Any], reserve: int) -> dict:
        key = self._key(country, page, params)
        if key in self._memo:
            return self._memo[key]
        cache_path = self.cache_dir / f"{key}.json" if self.cache_dir else None
        if cache_path and cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))

        with self._budget_lock:
            if self.requests_made >= self.max_requests - reserve:
                raise AdzunaBudgetExceeded(f"request budget of {self.max_requests} used up")
            self.requests_made += 1

        data = self._request_with_retry(country, page, params)
        self._memo[key] = data
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(data), encoding="utf-8")
        return data

    def _request_with_retry(self, country: str, page: int, params: dict[str, Any]) -> dict:
        @retry(
            retry=retry_if_exception_type((AdzunaRateLimitError, AdzunaUpstreamError)),
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=self._retry_wait_s, max=10 * self._retry_wait_s),
            reraise=True,
        )
        def _do() -> dict:
            self._limiter.wait()
            return self._request_once(country, page, params)

        return _do()

    def _request_once(self, country: str, page: int, params: dict[str, Any]) -> dict:
        url = BASE_URL.format(country=country, page=page)
        query = {"app_id": self._app_id, "app_key": self._app_key, **params}
        try:
            resp = self._http.get(url, params=query)
        except httpx.TimeoutException as e:
            raise AdzunaUpstreamError(f"timeout: {e}") from e
        except httpx.HTTPError as e:
            raise AdzunaUpstreamError(f"network error: {e}") from e

        if resp.status_code in (401, 403):
            raise AdzunaAuthError("Adzuna rejected the credentials (check ADZUNA_APP_ID/KEY)")
        if resp.status_code == 429:
            raise AdzunaRateLimitError("Adzuna rate limit hit (HTTP 429)")
        if resp.status_code >= 500:
            raise AdzunaUpstreamError(f"Adzuna server error (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise AdzunaBadRequestError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        return json.loads(self._redact(resp.text))

    def _redact(self, text: str) -> str:
        # Adzuna echoes app_id in redirect_url (utm_source); keep credentials out of state and logs.
        return text.replace(self._app_id, "REDACTED").replace(self._app_key, "REDACTED")

    @staticmethod
    def _key(country: str, page: int, params: dict[str, Any]) -> str:
        raw = json.dumps({"country": country, "page": page, **params}, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _to_posting(raw: dict, query: str) -> Posting:
    location = (raw.get("location") or {}).get("display_name")
    created = raw.get("created")
    return Posting(
        id=str(raw["id"]),
        title=(raw.get("title") or "").strip(),
        company=(raw.get("company") or {}).get("display_name"),
        location=location,
        cities=[location] if location else [],
        created=datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
        description=raw.get("description") or "",
        salary_min=raw.get("salary_min"),
        salary_max=raw.get("salary_max"),
        salary_is_predicted=str(raw.get("salary_is_predicted")) == "1",
        contract_time=raw.get("contract_time"),
        contract_type=raw.get("contract_type"),
        category=(raw.get("category") or {}).get("label"),
        url=raw.get("redirect_url"),
        query=query,
    )
