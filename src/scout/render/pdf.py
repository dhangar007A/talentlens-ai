"""Render a MarketBrief as a PDF. Formatting only: no number is computed here."""

from fpdf import FPDF

from scout.render.markdown import _DIMENSIONS
from scout.schemas.brief import MarketBrief

# Built-in Helvetica is Latin-1 only; LLM wording may contain dashes and quotes.
_REPLACEMENTS = str.maketrans(
    {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u00a0": " ",
        "\u2192": "->",
        "\u00d7": "x",
        "\u2026": "...",
    }
)


def render_pdf(brief: MarketBrief) -> bytes:
    pdf = _BriefPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.heading(f"Talent Market Brief: {brief.role}, {brief.location}", size=16)
    pdf.muted(
        f"{brief.country_code.upper()}  |  last {brief.date_window_days} days  |  "
        f"{brief.generated_at:%Y-%m-%d %H:%M} UTC  |  source: Adzuna"
    )
    outlook = brief.hiring_outlook
    pdf.heading("Summary")
    pdf.body(brief.summary)
    pdf.body(
        f"Hiring outlook: {outlook.rating} ({outlook.confidence} confidence). {outlook.reason}"
    )

    pdf.heading("Insights")
    for key, title in _DIMENSIONS:
        items = [i for i in brief.insights if i.dimension == key]
        if not items:
            continue
        pdf.heading(title, size=12)
        for insight in items:
            pdf.body(f"[{insight.confidence}] {insight.finding}")
            extra = f"Evidence: {insight.evidence_count}; {insight.confidence_reason}" + (
                f"  Caveat: {insight.caveat}" if insight.caveat else ""
            )
            pdf.muted(extra)

    rec = brief.recommendations
    pdf.heading("Recommendations")
    pdf.body(f"Job title: {rec.job_title}. {rec.title_rationale}")
    if rec.salary_band:
        b = rec.salary_band
        pdf.body(
            f"Salary band: {b.p25:,.0f} to {b.p75:,.0f} {b.currency} ({b.period}), "
            f"median {b.median:,.0f}, from {b.based_on} disclosed salaries. {rec.salary_guidance}"
        )
    else:
        pdf.body(f"Salary band: not available. {rec.salary_guidance}")
    skills = ", ".join(rec.lead_skills) if rec.lead_skills else "none identified"
    pdf.body(f"Lead skills: {skills}. {rec.skills_rationale}")

    pdf.heading("Hiring outlook")
    pdf.body(f"{outlook.rating} ({outlook.confidence} confidence): {outlook.reason}")
    for signal in outlook.signals:
        pdf.body(f"- {signal}")

    pdf.heading("Run notes")
    notes = brief.run_notes
    pdf.body(f'Request: "{notes.request}"')
    if notes.questions_asked:
        for qa in notes.questions_asked:
            pdf.body(f"- {qa.question} -> {qa.answer}")
    else:
        pdf.body("Questions asked: none (request was clear)")
    pdf.body(
        f"Postings: {notes.postings_fetched} fetched, {notes.postings_analysed} judged relevant"
    )
    for label, items in (
        ("Searches", notes.searches),
        ("Search broadening", notes.search_adjustments),
        ("Assumptions", notes.assumptions),
        ("Data notes", notes.data_notes),
        ("Warnings", notes.warnings),
    ):
        if items:
            pdf.heading(label, size=12)
            for item in items:
                pdf.body(f"- {item}")

    if brief.sources:
        pdf.heading("Sources")
        for s in brief.sources:
            line = f"- {s.title}"
            if s.company:
                line += f"  |  {s.company}"
            if s.location:
                line += f"  |  {s.location}"
            pdf.body(line)

    return bytes(pdf.output())


class _BriefPDF(FPDF):
    def __init__(self) -> None:
        super().__init__(format="A4")
        self.set_margins(16, 16, 16)

    def heading(self, text: str, size: int = 13) -> None:
        self.ln(3)
        self.set_font("Helvetica", "B", size)
        self.set_text_color(28, 25, 23)
        self.multi_cell(0, 7, _safe(text))
        self.ln(1)

    def body(self, text: str) -> None:
        self.set_font("Helvetica", "", 10)
        self.set_text_color(28, 25, 23)
        self.multi_cell(0, 5.5, _safe(text))
        self.ln(1)

    def muted(self, text: str) -> None:
        self.set_font("Helvetica", "", 9)
        self.set_text_color(87, 83, 78)
        self.multi_cell(0, 5, _safe(text))
        self.ln(1)


def _safe(text: str) -> str:
    return text.translate(_REPLACEMENTS).encode("latin-1", "replace").decode("latin-1")
