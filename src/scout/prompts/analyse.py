"""Prompt for per-posting extraction in analyse_batch."""

import json

from scout.schemas import HiringRequest, Posting

SYSTEM = """You extract facts from job postings for a talent market analysis. You do NOT \
summarise or count; you return one structured entry per posting and code does the statistics.

For every posting in the input, return exactly one entry with the same posting_id:
- is_relevant: is this posting for the requested role family? Judge by the title first, then \
the text. Seniority does not matter (a Senior or Junior version is still relevant). Mark \
false for different occupations that share words with the role, gig/AI-training/annotation \
work, and recruiter ads for unrelated roles.
- skills: concrete skills the posting asks for, as standard names. Descriptions are cut at 500 \
characters, so return only skills present in the text or unmistakable from the title \
(e.g. "Java Developer" -> Java, "Senior .NET Engineer" -> .NET). Do not invent skills typical \
for the role but not mentioned. Do not return the role itself or broad categories \
("software development", "engineering", "programming", "data analysis" for a Data Analyst, \
"cloud" without a platform) - prefer the specific tool, language, platform or method.
- seniority / work_mode: only when stated or clearly implied; otherwise null.
"""


def build_user_message(request: HiringRequest, batch: list[Posting]) -> str:
    payload = {
        "requested_role": request.role,
        "location": request.location,
        "postings": [
            {
                "posting_id": p.id,
                "title": p.title,
                "company": p.company,
                "text": p.description,
            }
            for p in batch
        ],
    }
    return json.dumps(payload, ensure_ascii=False)
