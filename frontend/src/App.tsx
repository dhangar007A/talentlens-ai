import { FormEvent, useState } from "react";
import { downloadBriefPdf, resumeRun, startRun } from "./api";
import type { InterruptPayload, MarketBrief, RunResponse, SearchPlan } from "./types";

type Screen = "idle" | "running" | "clarification" | "plan_review" | "completed" | "failed";

export default function App() {
  const [request, setRequest] = useState("Data Analyst, Bangalore");
  const [reviewPlan, setReviewPlan] = useState(false);
  const [run, setRun] = useState<RunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [needCode, setNeedCode] = useState(false);
  const [code, setCode] = useState(localStorage.getItem("demo_code") || "");

  const screen: Screen = busy
    ? "running"
    : run?.status === "completed"
      ? "completed"
      : run?.status === "failed"
        ? "failed"
        : run?.interrupt?.type === "clarification"
          ? "clarification"
          : run?.interrupt?.type === "plan_review"
            ? "plan_review"
            : "idle";

  async function apply(next: Promise<RunResponse>) {
    setBusy(true);
    setError(null);
    try {
      const result = await next;
      setRun(result);
    } catch (e) {
      const err = e as Error & { status?: number };
      if (err.status === 403) setNeedCode(true);
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function onStart(e: FormEvent) {
    e.preventDefault();
    if (code) localStorage.setItem("demo_code", code);
    void apply(startRun(request.trim(), reviewPlan));
  }

  return (
    <div className="app">
      <p className="eyebrow">Talent Market Scout</p>
      <h1>Evidence-backed hiring brief</h1>
      <p className="lede">
        Ask for a role and city. The agent searches live Adzuna postings, pauses if the request is
        ambiguous, and returns volume, pay, skills and a hiring outlook — with every number computed
        in code.
      </p>

      <form className="card" onSubmit={onStart}>
        <label htmlFor="request">Hiring request</label>
        <textarea
          id="request"
          value={request}
          onChange={(e) => setRequest(e.target.value)}
          placeholder="e.g. Software Engineer, Austin"
        />
        <div className="row">
          <label>
            <input
              type="checkbox"
              checked={reviewPlan}
              onChange={(e) => setReviewPlan(e.target.checked)}
            />{" "}
            Pause to review the search plan
          </label>
          <button className="btn" type="submit" disabled={busy || !request.trim()}>
            {busy ? "Running…" : "Run scout"}
          </button>
        </div>
        {needCode && (
          <div className="access">
            <label htmlFor="code">Demo access code</label>
            <input
              id="code"
              type="text"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Required on the public demo"
            />
          </div>
        )}
      </form>

      {error && <p className="error">{error}</p>}
      {run && <Progress names={run.progress} />}
      {screen === "clarification" && run?.interrupt && (
        <ClarificationForm
          payload={run.interrupt}
          disabled={busy}
          onSubmit={(answers) => apply(resumeRun(run.thread_id, { answers }))}
        />
      )}
      {screen === "plan_review" && run?.interrupt?.plan && (
        <PlanReviewForm
          plan={run.interrupt.plan}
          disabled={busy}
          onApprove={() => apply(resumeRun(run.thread_id, { action: "approve" }))}
          onEdit={(plan) => apply(resumeRun(run.thread_id, { action: "edit", plan }))}
        />
      )}
      {screen === "failed" && <p className="error">{run?.error || "The run failed."}</p>}
      {screen === "completed" && run?.brief && (
        <BriefView brief={run.brief} markdown={run.brief_markdown} threadId={run.thread_id} />
      )}
    </div>
  );
}

function Progress({ names }: { names: string[] }) {
  if (!names.length) return null;
  return (
    <div className="card">
      <strong>Progress</strong>
      <ol className="progress">
        {names.map((n, i) => (
          <li key={`${n}-${i}`}>{n.replaceAll("_", " ")}</li>
        ))}
      </ol>
    </div>
  );
}

function ClarificationForm({
  payload,
  disabled,
  onSubmit,
}: {
  payload: InterruptPayload;
  disabled: boolean;
  onSubmit: (answers: Record<string, string>) => void;
}) {
  const questions = payload.questions ?? [];
  const [answers, setAnswers] = useState<Record<string, string>>({});

  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(answers);
      }}
    >
      <p className="eyebrow">Clarification · round {payload.round ?? 1}</p>
      {(payload.ambiguities ?? []).map((a) => (
        <p className="muted" key={a}>
          {a}
        </p>
      ))}
      {questions.map((q) => (
        <div className="q" key={q.id}>
          <label>{q.question}</label>
          {q.options.length > 0 && (
            <div className="chips">
              {q.options.map((opt) => (
                <button
                  type="button"
                  key={opt}
                  className={`chip ${answers[q.id] === opt ? "active" : ""}`}
                  onClick={() => setAnswers({ ...answers, [q.id]: opt })}
                >
                  {opt}
                </button>
              ))}
            </div>
          )}
          <input
            type="text"
            value={answers[q.id] ?? ""}
            onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
            required
          />
        </div>
      ))}
      <button className="btn" type="submit" disabled={disabled}>
        Continue
      </button>
    </form>
  );
}

function PlanReviewForm({
  plan,
  disabled,
  onApprove,
  onEdit,
}: {
  plan: SearchPlan;
  disabled: boolean;
  onApprove: () => void;
  onEdit: (plan: SearchPlan) => void;
}) {
  const [draft, setDraft] = useState({
    title_variants: plan.title_variants.join(", "),
    exclude_terms: plan.exclude_terms.join(", "),
    where: plan.where,
    max_days_old: String(plan.max_days_old),
    target_postings: String(plan.target_postings),
  });

  return (
    <div className="card">
      <p className="eyebrow">Search plan</p>
      <p className="muted">{plan.rationale}</p>
      <label>Title variants</label>
      <input
        value={draft.title_variants}
        onChange={(e) => setDraft({ ...draft, title_variants: e.target.value })}
      />
      <label>Exclude terms</label>
      <input
        value={draft.exclude_terms}
        onChange={(e) => setDraft({ ...draft, exclude_terms: e.target.value })}
      />
      <label>Location</label>
      <input value={draft.where} onChange={(e) => setDraft({ ...draft, where: e.target.value })} />
      <div className="row">
        <div>
          <label>Max days old</label>
          <input
            value={draft.max_days_old}
            onChange={(e) => setDraft({ ...draft, max_days_old: e.target.value })}
          />
        </div>
        <div>
          <label>Target postings</label>
          <input
            value={draft.target_postings}
            onChange={(e) => setDraft({ ...draft, target_postings: e.target.value })}
          />
        </div>
      </div>
      <div className="toolbar">
        <button className="btn" type="button" disabled={disabled} onClick={onApprove}>
          Approve
        </button>
        <button
          className="btn secondary"
          type="button"
          disabled={disabled}
          onClick={() =>
            onEdit({
              ...plan,
              title_variants: draft.title_variants.split(",").map((s) => s.trim()).filter(Boolean),
              exclude_terms: draft.exclude_terms.split(",").map((s) => s.trim()).filter(Boolean),
              where: draft.where,
              max_days_old: Number(draft.max_days_old) || plan.max_days_old,
              target_postings: Number(draft.target_postings) || plan.target_postings,
            })
          }
        >
          Save edits and search
        </button>
      </div>
    </div>
  );
}

function BriefView({
  brief,
  markdown,
  threadId,
}: {
  brief: MarketBrief;
  markdown: string | null;
  threadId: string;
}) {
  const rec = brief.recommendations;
  const outlook = brief.hiring_outlook;
  const ratingClass = outlook.rating.startsWith("Hard") ? "Hard" : outlook.rating;

  function download(name: string, content: string, type: string) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <article className="card">
      <p className="eyebrow">
        {brief.country_code.toUpperCase()} · last {brief.date_window_days} days · Adzuna
      </p>
      <h2>
        {brief.role}, {brief.location}
      </h2>
      <p>
        <span className={`badge ${ratingClass}`}>{outlook.rating}</span>{" "}
        <span className={`badge ${outlook.confidence}`}>{outlook.confidence}</span>
      </p>
      <p>{brief.summary}</p>
      <p>
        <strong>{outlook.reason}</strong>
      </p>

      {(["demand", "compensation", "skills"] as const).map((dim) => {
        const items = brief.insights.filter((i) => i.dimension === dim);
        if (!items.length) return null;
        return (
          <section key={dim}>
            <h3>{dim === "demand" ? "Demand & volume" : dim === "compensation" ? "Compensation" : "Skills"}</h3>
            {items.map((i) => (
              <div className="insight" key={i.id}>
                <span className={`badge ${i.confidence}`}>{i.confidence}</span>
                <p>{i.finding}</p>
                <p className="muted">
                  {i.evidence_count} evidence · {i.confidence_reason}
                  {i.caveat ? ` · ${i.caveat}` : ""}
                </p>
              </div>
            ))}
          </section>
        );
      })}

      <h3>Recommendations</h3>
      <p>
        <strong>Title:</strong> {rec.job_title}. {rec.title_rationale}
      </p>
      {rec.salary_band ? (
        <p>
          <strong>Salary band:</strong> {fmt(rec.salary_band.p25)}–{fmt(rec.salary_band.p75)}{" "}
          {rec.salary_band.currency} ({rec.salary_band.period}), median {fmt(rec.salary_band.median)}{" "}
          from {rec.salary_band.based_on} disclosed salaries.
        </p>
      ) : (
        <p>
          <strong>Salary band:</strong> not available.
        </p>
      )}
      <p className="muted">{rec.salary_guidance}</p>
      <div className="skills">
        {rec.lead_skills.map((s) => (
          <span className="skill" key={s}>
            {s}
          </span>
        ))}
      </div>
      <p className="muted">{rec.skills_rationale}</p>

      <h3>Outlook signals</h3>
      <ul>
        {outlook.signals.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ul>

      {brief.sources.length > 0 && (
        <>
          <h3>Sources</h3>
          <table className="sources">
            <thead>
              <tr>
                <th>Posting</th>
                <th>Company</th>
                <th>Location</th>
              </tr>
            </thead>
            <tbody>
              {brief.sources.map((s) => (
                <tr key={s.id}>
                  <td>{s.url ? <a href={s.url}>{s.title}</a> : s.title}</td>
                  <td>{s.company}</td>
                  <td>{s.location}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <details>
        <summary>Run notes</summary>
        <p>
          Request: “{brief.run_notes.request}”. {brief.run_notes.postings_fetched} fetched,{" "}
          {brief.run_notes.postings_analysed} analysed.
        </p>
        {brief.run_notes.questions_asked.length > 0 && (
          <ul>
            {brief.run_notes.questions_asked.map((qa) => (
              <li key={qa.question}>
                {qa.question} → <em>{qa.answer}</em>
              </li>
            ))}
          </ul>
        )}
        <ul>
          {brief.run_notes.searches.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        {brief.run_notes.warnings.map((w) => (
          <p className="muted" key={w}>
            {w}
          </p>
        ))}
      </details>

      <div className="toolbar">
        <button
          className="btn ghost"
          type="button"
          onClick={() =>
            download("brief.json", JSON.stringify(brief, null, 2), "application/json")
          }
        >
          Download JSON
        </button>
        {markdown && (
          <button
            className="btn ghost"
            type="button"
            onClick={() => download("brief.md", markdown, "text/markdown")}
          >
            Download Markdown
          </button>
        )}
        <button
          className="btn ghost"
          type="button"
          onClick={() => {
            void downloadBriefPdf(threadId);
          }}
        >
          Download PDF
        </button>
      </div>
    </article>
  );
}

function fmt(n: number): string {
  return Math.round(n).toLocaleString();
}
