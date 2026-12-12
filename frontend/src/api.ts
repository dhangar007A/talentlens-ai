import type { RunResponse } from "./types";

function headers(): HeadersInit {
  const code = localStorage.getItem("demo_code") || "";
  const h: Record<string, string> = { "Content-Type": "application/json" };
  if (code) h["X-Demo-Code"] = code;
  return h;
}

async function parse<T>(res: Response): Promise<T> {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: string }).detail || res.statusText;
    const err = new Error(detail) as Error & { status: number };
    err.status = res.status;
    throw err;
  }
  return body as T;
}

export function getUserId(): string {
  let id = localStorage.getItem("scout_user_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("scout_user_id", id);
  }
  return id;
}

export function startRun(request: string, reviewPlan: boolean): Promise<RunResponse> {
  return fetch("/api/runs", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ request, user_id: getUserId(), review_plan: reviewPlan }),
  }).then((r) => parse<RunResponse>(r));
}

export function resumeRun(threadId: string, resume: unknown): Promise<RunResponse> {
  return fetch(`/api/runs/${threadId}/resume`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ resume }),
  }).then((r) => parse<RunResponse>(r));
}

export function getRun(threadId: string): Promise<RunResponse> {
  return fetch(`/api/runs/${threadId}`).then((r) => parse<RunResponse>(r));
}

export function fetchGraph(): Promise<{ mermaid: string }> {
  return fetch("/api/graph").then((r) => parse<{ mermaid: string }>(r));
}

export async function downloadBriefPdf(threadId: string): Promise<void> {
  const res = await fetch(`/api/runs/${threadId}/brief.pdf`, { headers: headers() });
  if (!res.ok) {
    throw new Error("Could not download PDF");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "brief.pdf";
  a.click();
  URL.revokeObjectURL(url);
}
