"""write_brief (LLM wording), finalize (deterministic assembly + validation), reject_request.

Division of labour (DECISIONS D3): numbers, confidence and the outlook rating come from
`state["evidence"]` (computed in code); the LLM only supplies wording, and any wording that
contains a number not present in the evidence is replaced by the template sentence.
"""

import logging
from datetime import UTC, datetime

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from scout.analysis.insights import money
from scout.analysis.skills import skill_key
from scout.analysis.validation import allowed_numbers, unsupported_numbers
from scout.context import ScoutContext, resolve_context
from scout.graph.nodes.preferences import save_preferences
from scout.prompts import brief as prompt
from scout.render.markdown import render_markdown, render_run_notes
from scout.schemas.brief import (
    QA,
    BriefDraft,
    BriefEvidence,
    HiringOutlook,
    Insight,
    MarketBrief,
    Recommendations,
    RunNotes,
    SourcePosting,
)
from scout.state import ScoutState

logger = logging.getLogger(__name__)

MAX_SOURCES = 15


def write_brief(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    ctx = resolve_context(runtime.context)
    plan = state["search_plan"]
    messages = [
        SystemMessage(prompt.SYSTEM),
        HumanMessage(
            prompt.build_user_message(
                state["request"],
                plan.where,
                plan.max_days_old,
                state["evidence"],
                state.get("clarifications", []),
            )
        ),
    ]
    try:
        draft: BriefDraft = ctx.llm.structured(BriefDraft).invoke(messages)
    except Exception as e:
        logger.exception("write_brief LLM call failed")
        return {
            "brief_draft": None,
            "warnings": [
                f"write_brief: LLM failed ({type(e).__name__}); brief uses template wording"
            ],
        }
    return {"brief_draft": draft}


def finalize(state: ScoutState, runtime: Runtime[ScoutContext] | None = None) -> dict:
    request = state["request"]
    plan = state["search_plan"]
    evidence: BriefEvidence = state["evidence"]
    draft: BriefDraft | None = state.get("brief_draft")
    where = plan.where or "whole country"
    window = plan.max_days_old
    new_warnings: list[str] = []

    allowed = allowed_numbers(
        *(c.fact for c in evidence.candidates),
        *(c.caveat or "" for c in evidence.candidates),
        *evidence.outlook.signals,
        evidence.outlook.default_reason,
        *(t.name for t in evidence.top_titles),
        request.role,
        where,
        str(window),
    )

    def checked(text: str | None, fallback: str, label: str) -> str:
        if not text or not text.strip():
            return fallback
        bad = unsupported_numbers(text, allowed)
        if bad:
            new_warnings.append(
                f"{label}: LLM wording contained numbers not in the evidence {sorted(bad)}; "
                "used the template sentence instead"
            )
            return fallback
        return text.strip()

    texts = {i.id: i.finding for i in draft.insights} if draft else {}
    insights = [
        Insight(
            id=c.id,
            dimension=c.dimension,
            finding=checked(texts.get(c.id), c.fact, f"insight {c.id}"),
            confidence=c.confidence,
            confidence_reason=c.confidence_reason,
            evidence_count=c.evidence_count,
            posting_ids=c.posting_ids,
            caveat=c.caveat,
        )
        for c in evidence.candidates
    ]

    outlook = HiringOutlook(
        rating=evidence.outlook.rating,
        reason=checked(draft and draft.outlook_reason, evidence.outlook.default_reason, "outlook"),
        confidence=evidence.outlook.confidence,
        signals=evidence.outlook.signals,
    )
    summary = checked(
        draft and draft.summary, template_summary(state, evidence, where, window), "summary"
    )

    default_title = evidence.top_titles[0].name if evidence.top_titles else request.role
    recommendations = Recommendations(
        job_title=checked(draft and draft.recommended_title, default_title, "recommended title"),
        title_rationale=checked(
            draft and draft.title_rationale,
            "The most common title among the relevant postings.",
            "title rationale",
        ),
        salary_band=evidence.salary_band,
        salary_guidance=salary_guidance(evidence),
        lead_skills=pick_lead_skills(draft.lead_skills if draft else [], evidence.top_skills),
        skills_rationale=checked(
            draft and draft.skills_rationale,
            "The skills most often named in the relevant postings.",
            "skills rationale",
        ),
    )

    run_notes = build_run_notes(state, extra_warnings=new_warnings)
    brief = MarketBrief(
        role=request.role,
        location=where,
        country_code=plan.country_code,
        date_window_days=window,
        generated_at=datetime.now(UTC),
        summary=summary,
        insights=insights,
        recommendations=recommendations,
        hiring_outlook=outlook,
        run_notes=run_notes,
        sources=sources_for(insights, state),
    )
    if runtime is not None:
        save_preferences(state, runtime)
    return {"brief": brief, "brief_markdown": render_markdown(brief), "warnings": new_warnings}


def template_summary(state: ScoutState, evidence: BriefEvidence, where: str, window: int) -> str:
    stats = state["stats"]
    d, s = stats.demand, stats.salary
    role = state["request"].role
    rating = evidence.outlook.rating
    if d.relevant_postings == 0:
        return (
            f"No relevant {role} postings were found in {where} in the last {window} days, so the "
            f"market could not be sized. Hiring outlook: {rating} ({evidence.outlook.confidence} "
            "confidence)."
        )
    pay = (
        f"Disclosed pay has a median of {money(s.median, s.currency)} per year."
        if s.median is not None
        else "Too few postings disclose pay for a reliable salary band."
    )
    return (
        f"{d.relevant_postings} relevant {role} postings from {d.unique_employers} employers in "
        f"{where} over the last {window} days. {pay} Hiring outlook: {rating}."
    )


def salary_guidance(evidence: BriefEvidence) -> str:
    band = evidence.salary_band
    if band is None:
        return (
            "Too few postings disclose pay to recommend a band; benchmark against employer "
            "salary surveys or widen the search."
        )
    guidance = (
        f"Advertise within the middle 50% ({money(band.p25, band.currency)} to "
        f"{money(band.p75, band.currency)}); aim toward the upper end to compete for scarce or "
        "senior candidates."
    )
    pay = next((c for c in evidence.candidates if c.id == "compensation.band"), None)
    if pay and pay.confidence == "Low":
        guidance += " Low confidence: based on few disclosed salaries."
    return guidance


def pick_lead_skills(proposed: list[str], top_skills: list[str]) -> list[str]:
    """Keep the LLM's picks that are real top skills (by canonical key); top up to 3; max 6."""
    by_key = {skill_key(s): s for s in top_skills}
    chosen: list[str] = []
    for name in proposed:
        canonical = by_key.get(skill_key(name))
        if canonical and canonical not in chosen:
            chosen.append(canonical)
    for name in top_skills:
        if len(chosen) >= 3:
            break
        if name not in chosen:
            chosen.append(name)
    return chosen[:6]


def sources_for(insights: list[Insight], state: ScoutState) -> list[SourcePosting]:
    by_id = {p.id: p for p in state.get("postings", [])}
    cited = list(dict.fromkeys(pid for i in insights for pid in i.posting_ids))
    sources = []
    for pid in cited[:MAX_SOURCES]:
        p = by_id.get(pid)
        if p:
            sources.append(
                SourcePosting(
                    id=p.id,
                    title=p.title,
                    company=p.company,
                    location=p.location,
                    posted=p.created.date().isoformat() if p.created else None,
                    url=p.url,
                )
            )
    return sources


def build_run_notes(state: ScoutState, extra_warnings: list[str] | None = None) -> RunNotes:
    assessment = state.get("assessment")
    stats = state.get("stats")
    searches = [
        f"'{r.query}' in '{r.where or 'whole country'}' (attempt {r.attempt}, last {r.max_days_old} "
        f"days): {r.relevant} of {r.results} fetched matched the title; Adzuna total {r.total_count}"
        + (f"; error: {r.error}" if r.error else "")
        for r in state.get("fetch_log", [])
    ]
    review = state.get("plan_review")
    if review:
        searches = [f"Plan review: {review.action} ({review.note})"] + searches
    return RunNotes(
        request=state["raw_request"],
        questions_asked=[
            QA(question=qa.question, answer=qa.answer) for qa in state.get("clarifications", [])
        ],
        postings_fetched=len(state.get("postings", [])),
        postings_analysed=stats.demand.relevant_postings if stats else 0,
        searches=searches,
        search_adjustments=state.get("search_adjustments", []),
        assumptions=assessment.assumptions if assessment else [],
        data_notes=stats.data_notes if stats else [],
        warnings=[*state.get("warnings", []), *(extra_warnings or [])],
    )


def reject_request(state: ScoutState) -> dict:
    """End the run cleanly when the request cannot be searched (no role / unsupported location)."""
    request = state.get("request")
    reason = "the request could not be understood"
    if request is not None and not request.role.strip():
        reason = "no job role was given"
    elif request is not None and request.country_code is None:
        reason = f"'{request.location or 'the location'}' is not in a country the jobs API covers"
    warning = f"run stopped: {reason}"
    lines = [
        "# No brief produced",
        "",
        f"The agent stopped because {reason}. Try again with a specific role and a city in one of: "
        "UK, US, Australia, Austria, Belgium, Brazil, Canada, France, Germany, India, Italy, Mexico, "
        "Netherlands, New Zealand, Poland, Singapore, South Africa, Spain, Switzerland.",
        "",
        "## Run notes",
        "",
        *render_run_notes(build_run_notes(state, extra_warnings=[warning])),
    ]
    return {"brief_markdown": "\n".join(lines) + "\n", "warnings": [warning]}
