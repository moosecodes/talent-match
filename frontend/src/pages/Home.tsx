import { Link } from "react-router";
import { RecommendationBadge, Score } from "../components/Score";

const PREVIEW = [
  { name: "Senior ML Engineer", score: 92, rec: "Strong Yes" as const },
  { name: "Backend Developer", score: 74, rec: "Yes" as const },
  { name: "Full-Stack Developer", score: 58, rec: "Maybe" as const },
  { name: "Data Analyst", score: 31, rec: "No" as const },
];

const STEPS = [
  {
    title: "Extract requirements",
    body: "The job description PDF is parsed and the model returns a validated JobRequirements object: core skills with related tools, nice-to-haves and hard constraints like work authorization.",
  },
  {
    title: "Evaluate every resume",
    body: "Each PDF or DOCX resume is scored 0–100 against those requirements. The model must cite matches the resume supports and list anything uncertain as a gap.",
  },
  {
    title: "Rank and explain",
    body: "Candidates are ranked by fit score with a recommendation, strong matches, gaps, red flags and a short rationale. Results export to CSV.",
  },
];

const STACK = ["Python 3.11", "FastAPI", "LangChain", "OpenAI structured outputs", "Pydantic", "pandas", "PyPDF", "React + TypeScript", "Docker", "Caddy"];

export default function Home() {
  return (
    <>
      <section className="hero">
        <div>
          <div className="eyebrow">Applied generative AI</div>
          <h1>Rank resumes against a job description, with reasons.</h1>
          <p className="lead">
            Talent Match uses an LLM with schema-validated output to pull the real requirements out of a job posting, then
            scores each candidate on evidence from their resume.
          </p>
          <div className="row">
            <Link to="/demo" className="btn btn-primary">
              See the Demo
            </Link>
            <Link to="/screen" className="btn btn-secondary">
              Screen Your Own Resumes
            </Link>
          </div>
        </div>
        <div className="card hero-preview" aria-label="Example ranking">
          {PREVIEW.map((p) => (
            <div key={p.name} className="preview-row">
              <span className="preview-name">{p.name}</span>
              <Score value={p.score} />
              <RecommendationBadge value={p.rec} />
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>How it works</h2>
        </div>
        <div className="grid-3">
          {STEPS.map((s, i) => (
            <div key={s.title} className="card">
              <div className="step-num">{i + 1}</div>
              <h3>{s.title}</h3>
              <p className="muted" style={{ margin: 0 }}>
                {s.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Architecture</h2>
        </div>
        <div className="card stack">
          <div className="arch" role="list" aria-label="Pipeline">
            <div className="arch-node" role="listitem">
              <strong>Job description PDF</strong>
              PyPDF loader, whitespace normalized
            </div>
            <span className="arch-arrow" aria-hidden="true">→</span>
            <div className="arch-node llm" role="listitem">
              <strong>LLM · JobRequirements</strong>
              Structured output, validated by Pydantic, retried on bad output
            </div>
            <span className="arch-arrow" aria-hidden="true">→</span>
            <div className="arch-node llm" role="listitem">
              <strong>LLM · CandidateEvaluation</strong>
              One call per resume (PDF/DOCX), run in parallel
            </div>
            <span className="arch-arrow" aria-hidden="true">→</span>
            <div className="arch-node" role="listitem">
              <strong>Ranking</strong>
              pandas sort, top-3 summary, CSV export
            </div>
          </div>
          <p className="muted small" style={{ margin: 0 }}>
            The web app streams progress to the browser as each resume is scored. Uploaded files are read in memory and
            deleted right away; results expire after an hour.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))" }}>
          <div className="card">
            <h3>From course project to product</h3>
            <p className="muted">
              Talent Match began as a graded assignment for the Johns Hopkins University Applied Generative AI
              certification: a single Python script. The schemas, prompts and scoring guidance from that version are
              unchanged here, and automated tests check every prompt against the original.
            </p>
            <p className="muted" style={{ margin: 0 }}>
              On top of it: a FastAPI service, live progress streaming, upload validation, access control, rate limits
              and this React front end.
            </p>
          </div>
          <div className="card">
            <h3>Built with</h3>
            <div className="tags" style={{ marginBottom: 16 }}>
              {STACK.map((t) => (
                <span key={t} className="chip">
                  {t}
                </span>
              ))}
            </div>
            <h3>Use it responsibly</h3>
            <p className="muted" style={{ margin: 0 }}>
              Scores come from a language model and can be wrong or biased. Use them to support a human reviewer, never
              as the hiring decision.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
