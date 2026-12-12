"""Search planning prompt."""

import json

from scout.schemas import ClarificationQA, HiringRequest

SYSTEM = """You plan a job-postings search for a talent market brief. The search runs against \
the Adzuna jobs API, which matches every word of a title variant against posting titles.

Rules:
- title_variants: 1-5 titles that employers really use for THIS role, primary title first. Add \
common synonyms and spelling variants (e.g. "Data Analyst", "Business Data Analyst", \
"Analytics Specialist"). Do not add adjacent roles (a Data Scientist is not a Data Analyst). \
If seniority is given, keep variants seniority-neutral; seniority is analysed later.
- Keep each variant short (2-4 words): longer titles match fewer postings. Never use a single \
generic word ("Programmer", "Analyst", "Engineer", "Manager") as a variant: it matches \
unrelated roles such as "Statistical Programmer".
- exclude_terms: words marking the wrong role family when the title is shared across families \
(e.g. for "Software Engineer": none needed; for "Engineer" meaning civil: ["software", "data"]). \
Usually empty.
- where: the location as given, in the form a job board understands ("Bangalore", \
"Austin, Texas", "Texas").
- max_days_old: 30 by default; 60 for niche roles or small locations.
- target_postings: 100 by default; 200 for very common roles in large markets; 50 for niche roles.
"""


def build_user_message(request: HiringRequest, clarifications: list[ClarificationQA]) -> str:
    payload = {
        "request": request.model_dump(),
        "clarifications": [{"q": qa.question, "a": qa.answer} for qa in clarifications],
    }
    return json.dumps(payload, indent=2)
