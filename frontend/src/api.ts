// Types mirror the Pydantic schemas in talent_match/core/schemas.py

export type Seniority = "Intern" | "Junior" | "Mid" | "Senior" | "Staff" | "Principal" | "Unknown";
export type Recommendation = "Strong Yes" | "Yes" | "Maybe" | "No";

export interface SkillGroup {
  core_skill: string;
  additional_skills: string[];
}

export interface JobRequirements {
  title: string | null;
  seniority: Seniority | null;
  core_skills: SkillGroup[];
  nice_to_have: string[];
  must_have_constraints: string[];
}

export interface CandidateResult {
  resume_file: string;
  truncated: boolean;
  candidate_name: string | null;
  overall_fit_score: number;
  strong_matches: string[];
  gaps: string[];
  red_flags: string[];
  rationale: string;
  recommendation: Recommendation;
}

export interface ResumeError {
  resume_file: string;
  error: string;
}

export interface Stats {
  evaluated: number;
  failed: number;
  top_score: number | null;
  average_score: number | null;
}

export interface ScreeningResult {
  requirements: JobRequirements;
  results: CandidateResult[];
  errors: ResumeError[];
  summary_markdown: string;
  stats: Stats;
}

export interface DemoSummary {
  id: string;
  title: string;
  job_file: string;
  candidates: number;
  top_score: number | null;
  model: string;
  generated_at: string;
}

export interface Demo extends ScreeningResult {
  id: string;
  title: string;
  job_file: string;
  model: string;
  generated_at: string;
}

export interface AppConfig {
  version: string;
  live_enabled: boolean;
  provider: string;
  model: string;
  max_resumes: number;
  max_file_mb: number;
  result_ttl_minutes: number;
  screenings_left_today: number;
}

export interface Screening extends Partial<ScreeningResult> {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  job_file: string;
  resume_files: string[];
  error: string | null;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = "Some fields are missing or invalid.";
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  config: () => request<AppConfig>("/api/config"),
  demos: () => request<DemoSummary[]>("/api/demo"),
  demo: (id: string) => request<Demo>(`/api/demo/${encodeURIComponent(id)}`),
  demoCsvUrl: (id: string) => `/api/demo/${encodeURIComponent(id)}/csv`,
  checkCode: (code: string) =>
    request<{ ok: boolean }>("/api/access", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    }),
  startScreening: (code: string, job: File, resumes: File[]) => {
    const form = new FormData();
    form.append("job_description", job);
    resumes.forEach((r) => form.append("resumes", r));
    return request<{ id: string }>("/api/screenings", {
      method: "POST",
      headers: { "X-Access-Code": code },
      body: form,
    });
  },
  screening: (id: string) => request<Screening>(`/api/screenings/${encodeURIComponent(id)}`),
  screeningEventsUrl: (id: string) => `/api/screenings/${encodeURIComponent(id)}/events`,
  screeningCsvUrl: (id: string) => `/api/screenings/${encodeURIComponent(id)}/csv`,
};

// Per-tab convenience only: the code is re-checked by the server on every request
const CODE_KEY = "talent-match:access-code";
export const savedCode = {
  get: (): string => {
    try {
      return sessionStorage.getItem(CODE_KEY) ?? "";
    } catch {
      return "";
    }
  },
  set: (code: string) => {
    try {
      sessionStorage.setItem(CODE_KEY, code);
    } catch {
      /* storage unavailable */
    }
  },
  clear: () => {
    try {
      sessionStorage.removeItem(CODE_KEY);
    } catch {
      /* storage unavailable */
    }
  },
};
