"""Evidence building, number validation, finalize fallbacks and Markdown rendering."""

from datetime import UTC, datetime, timedelta

from scout.analysis.demand import compute_demand, compute_signals
from scout.analysis.insights import build_evidence
from scout.analysis.salary import compute_salary
from scout.analysis.skills import compute_skills
from scout.analysis.validation import allowed_numbers, unsupported_numbers
from scout.graph.nodes.outputs import finalize, pick_lead_skills
from scout.render.pdf import render_pdf
from scout.schemas import HiringRequest, Posting, SearchPlan
from scout.schemas.analysis import MarketBaseline, MarketStats, PostingExtraction
from scout.schemas.brief import BriefDraft, InsightText
from scout.schemas.posting import FetchRecord

NOW = datetime.now(UTC)
REQUEST = HiringRequest(
    role="Data Analyst",
    location="Pune",
    country_code="in",
    seniority=None,
    work_mode=None,
    currency="INR",
)
PLAN = SearchPlan(
    title_variants=["Data Analyst"], exclude_terms=[], where="Pune", country_code="in",
    max_days_old=30, target_postings=100, rationale="",
)  # fmt: skip


def make_state(n: int = 40, with_pay: int = 12) -> dict:
    postings = [
        Posting(
            id=str(i), title="Data Analyst" if i % 3 else "Senior Data Analyst", company=f"Co{i % 7}",
            created=NOW - timedelta(days=i % 20), url=f"https://adzuna.example/{i}",
            salary_min=800_000 + i * 10_000 if i < with_pay else None,
            salary_max=1_000_000 + i * 10_000 if i < with_pay else None,
        )
        for i in range(n)
    ]  # fmt: skip
    extractions = {
        p.id: PostingExtraction(posting_id=p.id, is_relevant=True, skills=["SQL", "Excel"] if int(p.id) % 2 else ["SQL"], seniority=None, work_mode=None)
        for p in postings
    }  # fmt: skip
    log = [FetchRecord(attempt=0, query="Data Analyst", where="Pune", country_code="in", max_days_old=30, pages_requested=1, total_count=n, mean_salary=1_200_000)]  # fmt: skip
    demand = compute_demand(
        postings, extractions, excluded_irrelevant=0, fetch_log=log, date_window_days=30, now=NOW
    )
    baseline = MarketBaseline(where="Pune", max_days_old=30, total_count=5_000, mean_salary=900_000)
    stats = MarketStats(
        computed_at=NOW, demand=demand, salary=compute_salary(postings, "INR"),
        skills=compute_skills(list(extractions.values()), role="Data Analyst"),
        signals=compute_signals(demand, log, baseline), data_notes=["note"],
    )  # fmt: skip
    return {
        "raw_request": "Data Analyst, Pune",
        "request": REQUEST,
        "search_plan": PLAN,
        "postings": postings,
        "fetch_log": log,
        "stats": stats,
        "evidence": build_evidence(stats, postings, "Data Analyst", "Pune"),
        "warnings": [],
    }


def test_numbers_must_come_from_evidence():
    allowed = allowed_numbers("Median 1,450,000 INR; 66% posted in 7 days", "30 days")
    assert unsupported_numbers("A median of 1,450,000 INR and 66%", allowed) == set()
    assert unsupported_numbers("About 1.5 million INR", allowed) == {"1.5"}
    assert unsupported_numbers("Over 30 days, 2.0x", allowed) == {"2"}


def test_evidence_has_all_three_dimensions_with_traceable_ids():
    evidence = make_state()["evidence"]
    dims = {c.dimension for c in evidence.candidates}
    assert dims == {"demand", "compensation", "skills"}
    band = next(c for c in evidence.candidates if c.id == "compensation.band")
    assert band.evidence_count == 12 and band.confidence == "Medium"
    assert all(c.posting_ids for c in evidence.candidates if c.id != "compensation.premium")
    skills = next(c for c in evidence.candidates if c.id == "skills.top")
    assert skills.confidence == "Medium"  # capped: truncated descriptions
    assert evidence.salary_band and evidence.salary_band.currency == "INR"


def test_finalize_keeps_valid_wording_and_replaces_invented_numbers():
    state = make_state()
    ids = [c.id for c in state["evidence"].candidates]
    volume_fact = state["evidence"].candidates[0].fact
    draft = BriefDraft(
        summary="Pune has steady demand for data analysts; pay is moderate.",
        insights=[InsightText(id=i, finding=f"Rewritten {i}.") for i in ids[1:]]
        + [InsightText(id=ids[0], finding="Roughly 45 postings, about 12% more than last month.")],
        recommended_title="Data Analyst",
        title_rationale="Most common title.",
        lead_skills=["sql", "Tableau", "excel"],
        skills_rationale="Most requested.",
        outlook_reason="Plenty of postings but no pay premium.",
    )
    state["brief_draft"] = draft
    out = finalize(state)
    brief = out["brief"]

    by_id = {i.id: i for i in brief.insights}
    assert by_id[ids[0]].finding == volume_fact  # invented "45" and "12%" -> template
    assert by_id[ids[1]].finding == f"Rewritten {ids[1]}."
    assert any("not in the evidence" in w for w in out["warnings"])
    assert brief.summary == draft.summary
    assert brief.recommendations.lead_skills == ["SQL", "Excel"]  # Tableau is not a top skill
    assert brief.hiring_outlook.rating == state["evidence"].outlook.rating
    assert brief.sources and brief.sources[0].url.startswith("https://")
    assert "## Sources" in out["brief_markdown"] and "**[" in out["brief_markdown"]


def test_finalize_without_llm_draft_uses_templates():
    state = make_state(n=5, with_pay=0)
    state["brief_draft"] = None
    brief = finalize(state)["brief"]
    assert brief.summary.startswith("5 relevant Data Analyst postings")
    assert brief.recommendations.salary_band is None
    assert "Too few postings disclose pay" in brief.recommendations.salary_guidance
    assert brief.hiring_outlook.confidence == "Low"


def test_pdf_is_a_real_pdf_from_the_brief():
    state = make_state()
    state["brief_draft"] = None
    pdf = render_pdf(finalize(state)["brief"])
    assert pdf.startswith(b"%PDF")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(pdf) > 1000


def test_pick_lead_skills_tops_up_and_caps():
    assert pick_lead_skills([], ["SQL", "Excel", "Python", "R"]) == ["SQL", "Excel", "Python"]
    assert pick_lead_skills(["postgres"], ["PostgreSQL", "SQL"]) == ["PostgreSQL", "SQL"]
