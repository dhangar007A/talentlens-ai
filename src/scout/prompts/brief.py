"""Prompt for write_brief: word the brief around facts computed in code."""

import json

from scout.schemas import ClarificationQA, HiringRequest
from scout.schemas.brief import BriefEvidence

SYSTEM = """You write a talent market brief that a recruitment customer-success manager will hand \
to a hiring client. All analysis is already done: you receive FACTS computed from real job \
postings, a hiring OUTLOOK already decided by rules, and lists of real titles and skills. Your \
job is clear, specific wording.

Hard rules:
- Use ONLY numbers that appear in the input, copied exactly as written (same digits, commas and \
currency code). Never round, convert, add, estimate or invent a number. If you want to say \
something the facts do not quantify, say it without a number.
- Do not change confidence levels or the outlook rating, and do not contradict a caveat.
- Be specific to the role and location; no generic recruiting advice.

Writing:
- insights: one entry per fact id. State the fact plainly and add a short "so what" for a hiring \
client (e.g. what it means for the job ad, pay or reach).
- summary: 2-3 sentences covering how much demand there is, what it pays (or that pay data is \
thin), and how hard hiring will be.
- recommended_title: pick from top_titles; prefer the plain, most common title matching the \
request.
- lead_skills: 3-6 names copied exactly from top_skills; role-defining and most requested first.
- outlook_reason: one line explaining the given rating from the signals that drove it. Each \
signal ends with its score: +1 means more competition for candidates (pushes toward "Hard to \
fill"), -1 means less (pushes toward "Favourable"), +0 is neutral. Cite the scored signals in \
the right direction; you may mention one opposing signal with "although". Never present a +1 \
signal as a reason for "Favourable" or a -1 signal as a reason for "Hard to fill".
"""


def build_user_message(
    request: HiringRequest,
    where: str,
    window_days: int,
    evidence: BriefEvidence,
    clarifications: list[ClarificationQA],
) -> str:
    payload = {
        "request": {
            "role": request.role,
            "location": where or "whole country",
            "seniority": request.seniority,
            "work_mode": request.work_mode,
            "date_window_days": window_days,
            "clarifications": [{"q": qa.question, "a": qa.answer} for qa in clarifications],
        },
        "facts": [
            {
                "id": c.id,
                "fact": c.fact,
                "confidence": c.confidence,
                "caveat": c.caveat,
            }
            for c in evidence.candidates
        ],
        "outlook": {
            "rating": evidence.outlook.rating,
            "confidence": evidence.outlook.confidence,
            "score": evidence.outlook.score,
            "rule": "score >= 3: Hard to fill; score 1-2: Competitive; score <= 0: Favourable",
            "signals": evidence.outlook.signals,
            "reason_from_rules": evidence.outlook.default_reason,
        },
        "top_titles": [{"title": t.name, "postings": t.count} for t in evidence.top_titles],
        "top_skills": evidence.top_skills,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
