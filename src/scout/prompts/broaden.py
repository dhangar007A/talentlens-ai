"""Prompt for widening a search that returned too few relevant postings."""

import json

from scout.schemas import FetchRecord, SearchPlan

SYSTEM = """A job-postings search for a talent market brief found too few relevant postings. \
Widen it by one step so the next search finds more postings for the SAME role.

- Widen the location one level: city -> metro area/county/state or region; state/region -> empty \
string (whole country). Use names a job board understands.
- Optionally add up to 3 title variants employers use for the same role that the plan does not \
already contain, and that did not return zero results before. 2-4 words each, never adjacent \
roles and never single generic words.
"""


def build_user_message(plan: SearchPlan, fetch_log: list[FetchRecord], relevant_so_far: int) -> str:
    payload = {
        "current_plan": plan.model_dump(exclude={"rationale"}),
        "relevant_postings_so_far": relevant_so_far,
        "searches_so_far": [
            {"query": r.query, "where": r.where, "relevant": r.relevant, "total": r.total_count}
            for r in fetch_log
        ],
    }
    return json.dumps(payload, indent=2)
