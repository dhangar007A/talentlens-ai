"""Output nodes. write_brief is a stats-only draft until the structured brief lands in Phase 3."""

from scout.state import ScoutState


def write_brief(state: ScoutState) -> dict:
    request = state["request"]
    plan = state["search_plan"]
    stats = state.get("stats")
    lines = [f"# Talent market brief (draft): {request.role}, {plan.where or 'nationwide'}", ""]
    if stats is None:
        lines.append("No statistics were computed.")
    else:
        d, s, k, g = stats.demand, stats.salary, stats.skills, stats.signals
        lines += [
            "## Demand",
            f"- Relevant postings: **{d.relevant_postings}** in the last {d.date_window_days} days "
            f"({d.excluded_irrelevant} fetched postings judged irrelevant)",
            f"- Adzuna total matching ads: {d.adzuna_total_ads}",
            f"- Posted in last 7 days: {d.posted_last_7d} ({d.share_last_7d:.0%}); median age "
            f"{d.median_age_days} days",
            f"- Employers: {d.unique_employers}; top 5 hold {d.top5_employer_share:.0%}: "
            + ", ".join(f"{e.name} ({e.count})" for e in d.top_employers),
            "- Seniority mix: " + ", ".join(f"{m.name} {m.share:.0%}" for m in d.seniority_mix),
            "",
            "## Compensation",
            f"- Disclosed salaries: {s.disclosed}/{s.postings} ({s.disclosure_share:.0%}); "
            f"{s.predicted_excluded} Adzuna-estimated salaries excluded",
        ]
        if s.median is not None:
            lines.append(
                f"- Median {s.median:,.0f} {s.currency} ({s.period}); middle 50%: "
                f"{s.p25:,.0f} - {s.p75:,.0f}; based on {s.used} salaries"
            )
        else:
            lines.append(f"- Too few disclosed salaries for a band ({s.used})")
        lines += [*(f"- {c}" for c in s.conversions), "", "## Skills"]
        lines += [f"- {sk.name}: {sk.count} postings ({sk.share:.0%})" for sk in k.top_skills[:10]]
        lines += [
            "",
            "## Outlook signals",
            f"- Demand share of local job market: {g.demand_share}; pay premium vs local mean: "
            f"{g.pay_premium}; senior share: {g.senior_share}",
        ]
    lines += ["", "## Run notes", *_run_notes(state)]
    return {"brief_markdown": "\n".join(lines)}


def reject_request(state: ScoutState) -> dict:
    """End the run cleanly when the request cannot be searched (no role / unsupported location)."""
    request = state.get("request")
    reason = "the request could not be understood"
    if request is not None and not request.role.strip():
        reason = "no job role was given"
    elif request is not None and request.country_code is None:
        reason = f"'{request.location or 'the location'}' is not in a country the jobs API covers"
    lines = [
        "# No brief produced",
        "",
        f"The agent stopped because {reason}. Try again with a specific role and a city in one of: "
        "UK, US, Australia, Austria, Belgium, Brazil, Canada, France, Germany, India, Italy, Mexico, "
        "Netherlands, New Zealand, Poland, Singapore, South Africa, Spain, Switzerland.",
        "",
        "## Run notes",
        *_run_notes(state),
    ]
    return {"brief_markdown": "\n".join(lines), "warnings": [f"run stopped: {reason}"]}


def _run_notes(state: ScoutState) -> list[str]:
    notes = [f'- Request: "{state["raw_request"]}"']
    for qa in state.get("clarifications", []):
        notes.append(f"- Asked (round {qa.round}): {qa.question} -> answered: {qa.answer}")
    assessment = state.get("assessment")
    if assessment:
        notes += [f"- Assumption: {a}" for a in assessment.assumptions]
    notes += [f"- {a}" for a in state.get("search_adjustments", [])]
    for record in state.get("fetch_log", []):
        notes.append(
            f"- Search '{record.query}' in '{record.where or 'nationwide'}' (attempt {record.attempt}): "
            f"{record.relevant}/{record.results} relevant, Adzuna total {record.total_count}"
            + (f", error: {record.error}" if record.error else "")
        )
    stats = state.get("stats")
    if stats:
        notes += [f"- Data note: {n}" for n in stats.data_notes]
    notes += [f"- Warning: {w}" for w in state.get("warnings", [])]
    return notes
