"""Phase 0 data spike: call Adzuna for the two sample requests, save raw JSON fixtures,
and print the data-quality facts we need for salary/skills design decisions.

Run: uv run python scripts/adzuna_spike.py
Uses ~5 API requests.
"""

import json
import os
import statistics
from collections import Counter
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

QUERIES = [
    ("data_analyst_bangalore", "in", {"what": "data analyst", "where": "Bangalore"}),
    ("software_engineer_texas", "us", {"what": "software engineer", "where": "Texas"}),
    ("engineer_texas", "us", {"what": "engineer", "where": "Texas"}),
    ("baseline_bangalore", "in", {"where": "Bangalore", "results_per_page": 1}),
    ("baseline_texas", "us", {"where": "Texas", "results_per_page": 1}),
]


def fetch(country: str, params: dict) -> dict:
    query = {
        "app_id": os.environ["ADZUNA_APP_ID"],
        "app_key": os.environ["ADZUNA_APP_KEY"],
        "results_per_page": 50,
        "max_days_old": 30,
        "content-type": "application/json",
        **params,
    }
    resp = httpx.get(BASE.format(country=country, page=1), params=query, timeout=30)
    resp.raise_for_status()
    return resp.json()


def scrub(text: str) -> str:
    """Adzuna echoes app_id in redirect_url (utm_source); keep credentials out of fixtures."""
    for secret in (os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_APP_KEY"]):
        text = text.replace(secret, "REDACTED")
    return text


def summarise(name: str, data: dict) -> None:
    results = data.get("results", [])
    print(f"\n=== {name} ===")
    print(f"total count: {data.get('count')}, mean salary: {data.get('mean')}")
    print(f"page results: {len(results)}")
    if not results:
        return

    with_salary = [r for r in results if r.get("salary_min") is not None]
    predicted = [r for r in with_salary if str(r.get("salary_is_predicted")) == "1"]
    disclosed = [r for r in with_salary if str(r.get("salary_is_predicted")) != "1"]
    point = [r for r in disclosed if r.get("salary_min") == r.get("salary_max")]
    print(
        f"salary present: {len(with_salary)}, predicted: {len(predicted)}, "
        f"disclosed: {len(disclosed)}, disclosed min==max: {len(point)}"
    )
    if disclosed:
        mids = sorted(
            (r["salary_min"] + r.get("salary_max", r["salary_min"])) / 2 for r in disclosed
        )
        median = statistics.median(mids)
        print(f"disclosed midpoints: min={mids[0]:.0f} median={median:.0f} max={mids[-1]:.0f}")
        print(f"lowest 5 disclosed midpoints: {[round(m) for m in mids[:5]]}")

    desc_lens = [len(r.get("description") or "") for r in results]
    print(f"description length: mean={statistics.mean(desc_lens):.0f} max={max(desc_lens)}")

    dup_keys = Counter(
        (r["title"].lower().strip(), (r.get("company") or {}).get("display_name", "").lower())
        for r in results
    )
    dups = sum(c - 1 for c in dup_keys.values() if c > 1)
    print(f"duplicate (title, company) pairs on this page: {dups}")

    dates = sorted(r["created"] for r in results)
    print(f"created range: {dates[0]} .. {dates[-1]}")
    print(f"contract_time: {Counter(r.get('contract_time') for r in results).most_common()}")
    print(f"sample titles: {[r['title'] for r in results[:8]]}")
    print(f"sample keys: {sorted(results[0].keys())}")


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, country, params in QUERIES:
        try:
            data = fetch(country, params)
        except httpx.HTTPError as e:
            print(f"\n=== {name} === FAILED: {e}")
            continue
        (FIXTURES / f"adzuna_{name}.json").write_text(
            scrub(json.dumps(data, indent=2)), encoding="utf-8"
        )
        summarise(name, data)


if __name__ == "__main__":
    main()
