"""Render a MarketBrief as Markdown. Formatting only: no number is computed here."""

from scout.schemas.brief import Insight, MarketBrief, RunNotes

_DIMENSIONS = [
    ("demand", "Demand & volume"),
    ("compensation", "Compensation"),
    ("skills", "Skills"),
]


def render_markdown(brief: MarketBrief) -> str:
    rec, outlook = brief.recommendations, brief.hiring_outlook
    lines = [
        f"# Talent Market Brief: {brief.role}, {brief.location}",
        "",
        f"_{brief.country_code.upper()} · postings from the last {brief.date_window_days} days · "
        f"generated {brief.generated_at:%Y-%m-%d %H:%M} UTC · source: Adzuna_",
        "",
        "## Summary",
        "",
        brief.summary,
        "",
        f"**Hiring outlook: {outlook.rating}** ({outlook.confidence} confidence). {outlook.reason}",
        "",
        "## Insights",
    ]
    for key, heading in _DIMENSIONS:
        insights = [i for i in brief.insights if i.dimension == key]
        if insights:
            lines += ["", f"### {heading}", ""]
            lines += [line for i in insights for line in _insight(i)]

    lines += ["", "## Recommendations", ""]
    lines.append(f"- **Job title:** {rec.job_title}. {rec.title_rationale}")
    if rec.salary_band:
        b = rec.salary_band
        lines.append(
            f"- **Salary band:** {b.p25:,.0f} to {b.p75:,.0f} {b.currency} ({b.period}), "
            f"median {b.median:,.0f}, from {b.based_on} disclosed salaries. {rec.salary_guidance}"
        )
    else:
        lines.append(f"- **Salary band:** not available. {rec.salary_guidance}")
    skills = ", ".join(rec.lead_skills) if rec.lead_skills else "none identified"
    lines.append(f"- **Lead skills:** {skills}. {rec.skills_rationale}")

    lines += [
        "",
        "## Hiring outlook",
        "",
        f"**{outlook.rating}** ({outlook.confidence} confidence): {outlook.reason}",
        "",
    ]
    lines += (
        ["Signals (score contribution):", *[f"- {s}" for s in outlook.signals]]
        if outlook.signals
        else []
    )

    lines += ["", "## Run notes", "", *render_run_notes(brief.run_notes)]

    if brief.sources:
        lines += [
            "",
            "## Sources",
            "",
            "| Posting | Company | Location | Posted |",
            "|---|---|---|---|",
        ]
        for s in brief.sources:
            title = f"[{_cell(s.title)}]({s.url})" if s.url else _cell(s.title)
            lines.append(
                f"| {title} | {_cell(s.company)} | {_cell(s.location)} | {s.posted or ''} |"
            )
    return "\n".join(lines) + "\n"


def _insight(insight: Insight) -> list[str]:
    lines = [
        f"- **[{insight.confidence}]** {insight.finding}",
        f"  - Evidence: {insight.evidence_count} {'salaries' if insight.id == 'compensation.band' else 'postings'}"
        f"; confidence: {insight.confidence_reason}",
    ]
    if insight.caveat:
        lines.append(f"  - Caveat: {insight.caveat}")
    return lines


def render_run_notes(notes: RunNotes) -> list[str]:
    lines = [f'- **Request:** "{notes.request}"']
    if notes.questions_asked:
        lines.append("- **Questions asked:**")
        lines += [f"  - {qa.question} → _{qa.answer}_" for qa in notes.questions_asked]
    else:
        lines.append("- **Questions asked:** none (request was clear)")
    lines.append(
        f"- **Postings:** {notes.postings_fetched} unique postings fetched, "
        f"{notes.postings_analysed} judged relevant and analysed"
    )
    sections = [
        ("Searches", notes.searches),
        ("Search broadening", notes.search_adjustments),
        ("Assumptions", notes.assumptions),
        ("Data notes", notes.data_notes),
        ("Warnings", notes.warnings),
    ]
    for title, items in sections:
        if items:
            lines.append(f"- **{title}:**")
            lines += [f"  - {item}" for item in items]
    return lines


def _cell(text: str | None) -> str:
    return (text or "").replace("|", "/").replace("\n", " ")
