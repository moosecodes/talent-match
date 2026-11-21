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
  builder_model: string;
  max_build_documents: number;
  max_notes_chars: number;
}

export interface Screening extends Partial<ScreeningResult> {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  job_file: string;
  resume_files: string[];
  error: string | null;
}

// --- Build Resume (mirrors talent_match/builder/schemas.py) ---
export interface Evaluation {
  candidate_name: string | null;
  overall_fit_score: number;
  strong_matches: string[];
  gaps: string[];
  red_flags: string[];
  rationale: string;
  recommendation: Recommendation;
}

export interface ResumeContent {
  headline: string;
  summary: string;
  experience: { title: string; company: string; location?: string | null; start?: string | null; end?: string | null; bullets: string[] }[];
  projects: { name: string; description: string }[];
  education: { degree: string; school: string; year?: string | null; details?: string | null }[];
  skills: { category: string; items: string[] }[];
  certifications: string[];
  work_authorization?: string | null;
}

export interface Contact {
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  links: string[];
}

export interface BuildResult {
  requirements: JobRequirements;
  name: string;
  contact: Contact;
  resume: ResumeContent;
  resume_text: string;
  changes: string[];
  gaps: { requirement: string; suggestion: string }[];
  warnings: string[];
  before: Evaluation | null;
  after: Evaluation | null;
  original_resume: string | null;
  sources: string[];
  writer_model: string;
}

export interface Build extends Partial<BuildResult> {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  job_source: string;
  error: string | null;
}

export interface BuildInput {
  jobUrl?: string;
  jobText?: string;
  jobFile?: File | null;
  resume?: File | null;
  documents: File[];
  notes?: string;
}

export type PdfStyle = "modern" | "classic" | "compact";

export interface ExampleSummary {
  id: string;
  name: string;
  job_title: string;
  blurb: string;
  before: number | null;
  after: number | null;
}

export interface Example extends BuildResult {
  id: string;
  blurb: string;
  job_id: string;
  job_title: string;
  notes: string | null;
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
  demoJob: (id: string) =>
    request<{ id: string; title: string; job_file: string; text: string }>(`/api/demo/${encodeURIComponent(id)}/job`),
  demoResume: (id: string, resumeFile: string) =>
    request<{ resume_file: string; text: string }>(
      `/api/demo/${encodeURIComponent(id)}/resumes/${encodeURIComponent(resumeFile)}`,
    ),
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
  startBuild: (code: string, input: BuildInput) => {
    const form = new FormData();
    if (input.jobUrl) form.append("job_url", input.jobUrl);
    if (input.jobText) form.append("job_text", input.jobText);
    if (input.jobFile) form.append("job_file", input.jobFile);
    if (input.resume) form.append("resume", input.resume);
    input.documents.forEach((d) => form.append("documents", d));
    if (input.notes) form.append("notes", input.notes);
    return request<{ id: string }>("/api/builds", { method: "POST", headers: { "X-Access-Code": code }, body: form });
  },
  build: (id: string) => request<Build>(`/api/builds/${encodeURIComponent(id)}`),
  buildEventsUrl: (id: string) => `/api/builds/${encodeURIComponent(id)}/events`,
  buildPdfUrl: (id: string, style: PdfStyle) => `/api/builds/${encodeURIComponent(id)}/resume.pdf?style=${style}`,
  buildDocxUrl: (id: string) => `/api/builds/${encodeURIComponent(id)}/resume.docx`,
  examples: () => request<ExampleSummary[]>("/api/examples"),
  example: (id: string) => request<Example>(`/api/examples/${encodeURIComponent(id)}`),
  examplePdfUrl: (id: string, style: PdfStyle) => `/api/examples/${encodeURIComponent(id)}/resume.pdf?style=${style}`,
  exampleDocxUrl: (id: string) => `/api/examples/${encodeURIComponent(id)}/resume.docx`,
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
