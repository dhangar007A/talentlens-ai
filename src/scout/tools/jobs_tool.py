"""The jobs API exposed to the model as a LangChain tool (SPEC M6)."""

from typing import Any

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime

from scout.analysis.dedupe import head_noun_matches, title_matches
from scout.config import BASELINE_RESERVE, MAX_PAGES_PER_CALL, RESULTS_PER_PAGE
from scout.context import resolve_context
from scout.schemas import FetchRecord, Posting, SearchPlan
from scout.tools.adzuna_client import AdzunaError


@tool(response_format="content_and_artifact", parse_docstring=True)
def search_jobs(
    query: str, runtime: ToolRuntime[Any, Any], pages: int = 1, title_only: bool = True
) -> tuple[str, dict]:
    """Search live job postings for one job title in the planned location and date range.

    Returns a short summary: how many postings were fetched, how many have a matching title,
    Adzuna's total number of matching ads, and sample titles.

    Args:
        query: One job title to search for, e.g. "Data Analyst".
        pages: Pages of 50 postings to fetch (1-5). Use more pages for the primary title of a
            large market.
        title_only: True matches the query against posting titles only (precise). False also
            matches descriptions (broader, noisier).
    """
    plan: SearchPlan = runtime.state["search_plan"]
    adzuna = resolve_context(runtime.context).adzuna
    pages = max(1, min(pages, MAX_PAGES_PER_CALL))
    record = FetchRecord(
        attempt=runtime.state.get("fetch_attempt", 0),
        query=query,
        where=plan.where,
        country_code=plan.country_code,
        max_days_old=plan.max_days_old,
        pages_requested=pages,
    )

    fetched: list[Posting] = []
    for page in range(1, pages + 1):
        try:
            result = adzuna.search(
                plan.country_code,
                title_only=query if title_only else None,
                what=None if title_only else query,
                what_exclude=" ".join(plan.exclude_terms) or None,
                where=plan.where or None,  # empty = whole country
                max_days_old=plan.max_days_old,
                page=page,
                results_per_page=RESULTS_PER_PAGE,
                reserve=BASELINE_RESERVE,
            )
        except AdzunaError as e:
            record.error = f"{type(e).__name__}: {e}"
            break
        record.pages_fetched += 1
        record.total_count = result.total_count
        record.mean_salary = result.mean_salary
        fetched.extend(result.postings)
        if len(result.postings) < RESULTS_PER_PAGE:
            break  # last page

    # Title-only searches must match a full variant; description searches (a broadening step)
    # only need the head noun in the title, and the LLM relevance check filters further.
    relevant = [
        p
        for p in fetched
        if title_matches(p.title, [query, *plan.title_variants])
        or (not title_only and head_noun_matches(p.title, query))
    ]
    record.results = len(fetched)
    record.relevant = len(relevant)

    summary = (
        f"query='{query}': fetched {len(fetched)} postings from {record.pages_fetched} page(s), "
        f"{len(relevant)} with a matching title. Adzuna total matching ads: "
        f"{record.total_count if record.total_count is not None else 'unknown'}. "
        f"Requests left in budget: {adzuna.requests_left}."
    )
    if relevant:
        samples = list(dict.fromkeys(p.title for p in relevant))[:5]
        summary += f" Sample titles: {samples}."
    if record.error:
        summary += f" ERROR: {record.error}."

    artifact = {
        "postings": [p.model_dump(mode="json") for p in relevant],
        "record": record.model_dump(mode="json"),
    }
    return summary, artifact
