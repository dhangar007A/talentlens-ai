"""Turn MarketStats into insight candidates: the numbers, confidence and evidence of each finding.

The LLM later rewrites each candidate's `fact` into client-friendly wording; the numbers,
confidence and evidence here are what the final brief keeps.
"""

import re
from collections import Counter, defaultdict

from scout.analysis.confidence import cap, salary_confidence, volume_confidence
from scout.analysis.outlook import assess_outlook
from scout.config import MIN_POSTINGS
from scout.schemas.analysis import CountShare, MarketStats
from scout.schemas.brief import BriefEvidence, InsightCandidate, SalaryBand
from scout.schemas.posting import Posting

TOP_SKILLS_IN_FACT = 5


def money(value: float, currency: str) -> str:
    return f"{value:,.0f} {currency}"


def pct(share: float) -> str:
    return f"{share:.0%}"


def build_evidence(
    stats: MarketStats, relevant: list[Posting], role: str, where: str
) -> BriefEvidence:
    d, s, k, g = stats.demand, stats.salary, stats.skills, stats.signals
    n = d.relevant_postings
    window = d.date_window_days
    where = where or "the whole country"
    ids = [p.id for p in relevant[:5]]
    candidates: list[InsightCandidate] = []

    # ---- Demand
    if n == 0:
        candidates.append(
            InsightCandidate(
                id="demand.volume",
                dimension="demand",
                fact=f"No relevant {role} postings were found in {where} in the last {window} days.",
                confidence="Low",
                confidence_reason="no postings to analyse",
                evidence_count=0,
                posting_ids=[],
                caveat="The market may be very small or advertised under other titles.",
            )
        )
    else:
        level, reason = volume_confidence(n)
        total = (
            f"; Adzuna lists {d.adzuna_total_ads} ads matching the main title"
            if d.adzuna_total_ads
            else ""
        )
        candidates.append(
            InsightCandidate(
                id="demand.volume",
                dimension="demand",
                fact=f"{n} relevant {role} postings in {where} over the last {window} days{total}.",
                confidence=level,
                confidence_reason=reason,
                evidence_count=n,
                posting_ids=ids,
                caveat="Thin data: treat findings as directional." if n < MIN_POSTINGS else None,
            )
        )
        if d.median_age_days is not None:
            level, reason = volume_confidence(n)
            candidates.append(
                InsightCandidate(
                    id="demand.recency",
                    dimension="demand",
                    fact=f"{d.posted_last_7d} postings ({pct(d.share_last_7d)}) were posted in the last 7 "
                    f"days; the median posting is {d.median_age_days:g} days old.",
                    confidence=level,
                    confidence_reason=reason,
                    evidence_count=n,
                    posting_ids=ids,
                )
            )
        if d.top_employers:
            level, reason = volume_confidence(n)
            names = ", ".join(f"{e.name} ({e.count})" for e in d.top_employers)
            concentrated = d.top5_employer_share > 0.5
            candidates.append(
                InsightCandidate(
                    id="demand.employers",
                    dimension="demand",
                    fact=f"{d.unique_employers} employers are hiring; the top {len(d.top_employers)} "
                    f"({names}) account for {pct(d.top5_employer_share)} of postings.",
                    confidence=level,
                    confidence_reason=reason,
                    evidence_count=n,
                    posting_ids=[i for e in d.top_employers for i in e.posting_ids][:5],
                    caveat="Demand is concentrated in a few employers." if concentrated else None,
                )
            )
        stated = sum(m.count for m in d.seniority_mix)
        if stated >= 5:
            level, reason = volume_confidence(stated, "postings stating a level")
            mix = ", ".join(f"{m.name} {pct(m.share)}" for m in d.seniority_mix[:4])
            candidates.append(
                InsightCandidate(
                    id="demand.seniority",
                    dimension="demand",
                    fact=f"Among {stated} postings that state a level: {mix}.",
                    confidence=level,
                    confidence_reason=reason,
                    evidence_count=stated,
                    posting_ids=[i for m in d.seniority_mix for i in m.posting_ids][:5],
                )
            )

    # ---- Compensation
    if s.median is not None:
        level, reason = salary_confidence(s.used, s.p25, s.median, s.p75)
        candidates.append(
            InsightCandidate(
                id="compensation.band",
                dimension="compensation",
                fact=f"Disclosed pay: median {money(s.median, s.currency)} per year; middle 50% "
                f"{money(s.p25, s.currency)} to {money(s.p75, s.currency)} ({s.used} salaries).",
                confidence=level,
                confidence_reason=reason,
                evidence_count=s.used,
                posting_ids=s.posting_ids,
                caveat="; ".join(s.conversions) or None,
            )
        )
    elif n:
        candidates.append(
            InsightCandidate(
                id="compensation.band",
                dimension="compensation",
                fact=f"Only {s.disclosed} of {s.postings} postings disclose pay, too few for a "
                "reliable salary band.",
                confidence="Low",
                confidence_reason=f"only {s.disclosed} disclosed salaries (a band needs 5+)",
                evidence_count=s.disclosed,
                posting_ids=s.posting_ids,
            )
        )
    if n:
        level, reason = volume_confidence(s.postings)
        excluded = (
            f"; {s.predicted_excluded} Adzuna salary estimates were excluded"
            if s.predicted_excluded
            else ""
        )
        candidates.append(
            InsightCandidate(
                id="compensation.disclosure",
                dimension="compensation",
                fact=f"{s.disclosed} of {s.postings} postings ({pct(s.disclosure_share)}) disclose "
                f"pay{excluded}.",
                confidence=level,
                confidence_reason=reason,
                evidence_count=s.postings,
                posting_ids=s.posting_ids,
            )
        )
    if g.pay_premium is not None and g.role_mean_salary and g.baseline_mean_salary:
        basis = g.role_total_ads or 0
        candidates.append(
            InsightCandidate(
                id="compensation.premium",
                dimension="compensation",
                fact=f"Adzuna's average advertised pay for this search is "
                f"{money(g.role_mean_salary, s.currency)}, {g.pay_premium:.2f}x the average across "
                f"all local job ads ({money(g.baseline_mean_salary, s.currency)}).",
                confidence="Medium" if basis >= 30 else "Low",
                confidence_reason=f"Adzuna aggregate over {basis} matching ads; capped at Medium",
                evidence_count=basis,
                posting_ids=[],
                caveat="Adzuna averages include its own salary estimates.",
            )
        )

    # ---- Skills
    if k.top_skills:
        level, reason = volume_confidence(k.postings_with_skills, "postings naming skills")
        level = cap(level, "Medium")
        top = k.top_skills[:TOP_SKILLS_IN_FACT]
        listed = ", ".join(f"{t.name} in {t.count} ({pct(t.share)})" for t in top)
        candidates.append(
            InsightCandidate(
                id="skills.top",
                dimension="skills",
                fact=f"Most-requested skills across {k.analysed_postings} analysed postings: {listed}.",
                confidence=level,
                confidence_reason=reason + "; capped at Medium because descriptions are truncated",
                evidence_count=k.postings_with_skills,
                posting_ids=top[0].posting_ids,
                caveat="Descriptions are 500-character snippets, so shares are lower bounds.",
            )
        )
    elif n:
        candidates.append(
            InsightCandidate(
                id="skills.top",
                dimension="skills",
                fact="No specific skills could be extracted from the posting snippets.",
                confidence="Low",
                confidence_reason="no skills named in the analysed text",
                evidence_count=0,
                posting_ids=[],
            )
        )

    band = (
        SalaryBand(
            currency=s.currency,
            period=s.period,
            p25=s.p25,
            median=s.median,
            p75=s.p75,
            based_on=s.used,
        )
        if s.median is not None
        else None
    )
    return BriefEvidence(
        candidates=candidates,
        outlook=assess_outlook(stats),
        top_titles=top_titles(relevant),
        top_skills=[t.name for t in k.top_skills[:10]],
        salary_band=band,
    )


_NOISE = re.compile(r"[^a-z0-9+#. ]+")


def top_titles(postings: list[Posting], limit: int = 5) -> list[CountShare]:
    """Most common posting titles (case/punctuation-insensitive), with the commonest spelling."""
    groups: defaultdict[str, list[Posting]] = defaultdict(list)
    for p in postings:
        groups[" ".join(_NOISE.sub(" ", p.title.lower()).split())].append(p)
    ranked = sorted(groups.values(), key=len, reverse=True)[:limit]
    return [
        CountShare(
            name=Counter(p.title for p in group).most_common(1)[0][0],
            count=len(group),
            share=round(len(group) / len(postings), 3),
            posting_ids=[p.id for p in group[:5]],
        )
        for group in ranked
    ]
