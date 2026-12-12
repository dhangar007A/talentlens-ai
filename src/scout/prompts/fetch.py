"""Prompt for the tool-calling fetch step."""

import json

from scout.config import MAX_PAGES_PER_CALL, MAX_TOOL_CALLS_PER_ATTEMPT, RESULTS_PER_PAGE
from scout.schemas import SearchPlan

SYSTEM = f"""You gather live job postings for a talent market brief by calling the search_jobs \
tool. The location, country and date range are fixed by the search plan; you choose the \
title queries and how many pages to fetch.

Strategy:
1. Search the primary title first. Each page returns up to {RESULTS_PER_PAGE} postings; \
request enough pages (max {MAX_PAGES_PER_CALL}) to approach the target, but never more pages \
than the reported total can fill.
2. If the primary title falls short of the target, search other title variants.
3. Stop when the target is reached, when further variants are unlikely to add relevant \
postings, or after {MAX_TOOL_CALLS_PER_ATTEMPT} tool calls. Never repeat an identical call.
4. If a call reports an error, adapt (fewer pages, different variant). If it says the budget \
is used up or authentication failed, stop calling tools.
When finished, reply with one short sentence summarising what you collected. Do not analyse \
the postings."""


def build_user_message(
    plan: SearchPlan, attempt: int, postings_so_far: int, adjustments: list[str]
) -> str:
    payload = {
        "search_plan": plan.model_dump(exclude={"rationale"}),
        "fetch_attempt": attempt,
        "unique_postings_already_collected": postings_so_far,
    }
    message = "Collect postings for this plan:\n" + json.dumps(payload, indent=2)
    if attempt > 0:
        message += (
            "\n\nThis is a retry because earlier searches found too few relevant postings. "
            f"The plan was broadened: {adjustments[-1] if adjustments else 'see plan'}. "
            "Search the title variants in the broadened plan (an empty 'where' means the whole "
            "country). Earlier results are kept. If title-only searches for a variant returned 0 "
            "total ads before, it is unlikely to appear now: prefer new variants, and try the "
            "primary title once with title_only=false to catch postings that describe the role "
            "under a broader title."
        )
    return message
