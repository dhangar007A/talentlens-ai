export type RunStatus = "running" | "interrupted" | "completed" | "failed";

export interface ClarifyingQuestion {
  id: string;
  question: string;
  options: string[];
}

export interface SearchPlan {
  title_variants: string[];
  exclude_terms: string[];
  where: string;
  country_code: string;
  max_days_old: number;
  target_postings: number;
  rationale: string;
}

export interface InterruptPayload {
  type: "clarification" | "plan_review" | string;
  round?: number;
  ambiguities?: string[];
  questions?: ClarifyingQuestion[];
  plan?: SearchPlan;
}

export interface SalaryBand {
  currency: string;
  period: string;
  p25: number;
  median: number;
  p75: number;
  based_on: number;
}

export interface Insight {
  id: string;
  dimension: "demand" | "compensation" | "skills";
  finding: string;
  confidence: "High" | "Medium" | "Low";
  confidence_reason: string;
  evidence_count: number;
  posting_ids: string[];
  caveat: string | null;
}

export interface MarketBrief {
  role: string;
  location: string;
  country_code: string;
  date_window_days: number;
  generated_at: string;
  summary: string;
  insights: Insight[];
  recommendations: {
    job_title: string;
    title_rationale: string;
    salary_band: SalaryBand | null;
    salary_guidance: string;
    lead_skills: string[];
    skills_rationale: string;
  };
  hiring_outlook: {
    rating: "Favourable" | "Competitive" | "Hard to fill";
    reason: string;
    confidence: "High" | "Medium" | "Low";
    signals: string[];
  };
  run_notes: {
    request: string;
    questions_asked: { question: string; answer: string }[];
    postings_fetched: number;
    postings_analysed: number;
    searches: string[];
    search_adjustments: string[];
    assumptions: string[];
    data_notes: string[];
    warnings: string[];
  };
  sources: {
    id: string;
    title: string;
    company: string | null;
    location: string | null;
    posted: string | null;
    url: string | null;
  }[];
}

export interface RunResponse {
  thread_id: string;
  status: RunStatus;
  interrupt: InterruptPayload | null;
  brief: MarketBrief | null;
  brief_markdown: string | null;
  progress: string[];
  error: string | null;
}
