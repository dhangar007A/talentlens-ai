"""Output nodes. Phase 1: a count-only stub brief; replaced by the structured brief in Phase 3."""

from collections import Counter

from scout.state import ScoutState


def write_brief(state: ScoutState) -> dict:
    request = state["request"]
    postings = state.get("postings", [])
    plan = state["search_plan"]
    lines = [
        f"# Talent market brief (draft): {request.role}, {request.location}",
        "",
        f"- Unique relevant postings: **{len(postings)}** (target {plan.target_postings}, "
        f"last {plan.max_days_old} days)",
        f"- Title variants searched: {', '.join(plan.title_variants)}",
    ]
    totals = [r.total_count for r in state.get("fetch_log", []) if r.total_count is not None]
    if totals:
        lines.append(f"- Largest Adzuna total for one query: {max(totals)}")
    companies = Counter(p.company for p in postings if p.company)
    if companies:
        top = ", ".join(f"{c} ({n})" for c, n in companies.most_common(5))
        lines.append(f"- Top employers: {top}")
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
    for record in state.get("fetch_log", []):
        notes.append(
            f"- Search '{record.query}' (attempt {record.attempt}): {record.relevant}/{record.results} "
            f"relevant, Adzuna total {record.total_count}"
            + (f", error: {record.error}" if record.error else "")
        )
    notes += [f"- Warning: {w}" for w in state.get("warnings", [])]
    return notes
