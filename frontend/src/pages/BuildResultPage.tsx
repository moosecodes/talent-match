import { useEffect, useReducer, useState } from "react";
import { Link, useParams } from "react-router";
import { api, type BuildResult, type Evaluation, type JobRequirements, type PdfStyle } from "../api";
import Requirements from "../components/Requirements";
import ResumePreview from "../components/ResumePreview";
import { RecommendationBadge, Score } from "../components/Score";

type Stage = "connecting" | "requirements" | "profile" | "writing" | "scoring";

interface State {
  phase: "running" | "done" | "failed" | "missing";
  stage: Stage;
  requirements: JobRequirements | null;
  result: BuildResult | null;
  error: string | null;
}

type Action =
  | { type: "stage"; stage: Stage }
  | { type: "requirements"; data: JobRequirements }
  | { type: "done"; data: BuildResult }
  | { type: "failed" | "missing"; error: string };

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "stage":
      return { ...state, stage: action.stage };
    case "requirements":
      return { ...state, requirements: action.data };
    case "done":
      return { ...state, phase: "done", result: action.data };
    case "failed":
    case "missing":
      return { ...state, phase: action.type, error: action.error };
  }
}

const STEPS: { stage: Stage; label: string }[] = [
  { stage: "requirements", label: "Extract the job's requirements" },
  { stage: "profile", label: "Read your documents" },
  { stage: "writing", label: "Write the tailored resume" },
  { stage: "scoring", label: "Score your old and new resumes" },
];

export default function BuildResultPage() {
  const { buildId = "" } = useParams();
  const [state, dispatch] = useReducer(reducer, {
    phase: "running",
    stage: "connecting",
    requirements: null,
    result: null,
    error: null,
  });

  useEffect(() => {
    const source = new EventSource(api.buildEventsUrl(buildId));
    const on = (name: string, fn: (data: never) => void) =>
      source.addEventListener(name, (e) => fn(JSON.parse((e as MessageEvent).data) as never));
    on("stage", (d: { stage: Stage }) => dispatch({ type: "stage", stage: d.stage }));
    on("requirements", (d: JobRequirements) => dispatch({ type: "requirements", data: d }));
    on("done", (d: BuildResult) => dispatch({ type: "done", data: d }));
    on("failed", (d: { error: string }) => dispatch({ type: "failed", error: d.error }));
    source.addEventListener("end", () => source.close());
    source.onerror = () => {
      if (source.readyState === EventSource.CLOSED) {
        api.build(buildId).catch((e) => dispatch({ type: "missing", error: e.message }));
      }
    };
    return () => source.close();
  }, [buildId]);

  if (state.phase === "missing") {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>Resume not found</h1>
        <p className="muted">{state.error}</p>
        <Link to="/build" className="btn btn-primary">
          Build a resume
        </Link>
      </div>
    );
  }

  if (state.phase === "done" && state.result) return <Finished id={buildId} result={state.result} />;

  const current = STEPS.findIndex((s) => s.stage === state.stage);
  return (
    <div className="stack" style={{ gap: 24 }}>
      <div>
        <div className="eyebrow">Build Resume</div>
        <h1 style={{ marginBottom: 0 }}>Tailoring your resume</h1>
      </div>
      {state.phase === "failed" ? (
        <div className="alert alert-error">
          {state.error} <Link to="/build">Try again</Link>
        </div>
      ) : (
        <div className="card">
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={s.stage} className={i < current ? "done" : i === current ? "active" : ""}>
                <span className="dot">{i < current ? "✓" : ""}</span> {s.label}
              </li>
            ))}
          </ol>
        </div>
      )}
      {state.requirements && <Requirements req={state.requirements} />}
    </div>
  );
}

function Finished({ id, result }: { id: string; result: BuildResult }) {
  const [style, setStyle] = useState<PdfStyle>("modern");
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(result.resume_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard blocked */
    }
  };

  return (
    <div className="stack" style={{ gap: 28 }}>
      <div className="section-head" style={{ marginBottom: 0 }}>
        <div>
          <div className="eyebrow">Build Resume</div>
          <h1 style={{ marginBottom: 0 }}>Your tailored resume</h1>
        </div>
        <Link to="/build" className="btn btn-secondary">
          Build another
        </Link>
      </div>

      <ScoreComparison before={result.before} after={result.after} originalName={result.original_resume} />

      {result.warnings.length > 0 && (
        <div className="alert alert-warn">
          <strong>Checked against your documents:</strong>
          <ul className="list-plain" style={{ marginTop: 6 }}>
            {result.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="build-grid">
        <ResumePreview name={result.name} contact={result.contact} resume={result.resume} />

        <aside className="stack" style={{ gap: 16 }}>
          <div className="card stack" style={{ gap: 12 }}>
            <h3 style={{ margin: 0 }}>Download</h3>
            <label className="small muted" htmlFor="pdf-style">
              PDF style
            </label>
            <select id="pdf-style" value={style} onChange={(e) => setStyle(e.target.value as PdfStyle)}>
              <option value="modern">Modern</option>
              <option value="classic">Classic</option>
              <option value="compact">Compact</option>
            </select>
            <div className="row">
              <a className="btn btn-primary" href={api.buildPdfUrl(id, style)} download>
                PDF
              </a>
              <a className="btn btn-secondary" href={api.buildDocxUrl(id)} download>
                Word
              </a>
              <button type="button" className="btn btn-ghost" onClick={copy}>
                {copied ? "Copied" : "Copy text"}
              </button>
            </div>
            <p className="small muted" style={{ margin: 0 }}>
              Kept on the server for about an hour. Download it to keep it.
            </p>
          </div>

          {result.changes.length > 0 && (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>What changed</h3>
              <ul className="list-plain">
                {result.changes.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          )}

          {result.gaps.length > 0 && (
            <div className="card">
              <h3 style={{ marginTop: 0 }}>Gaps to consider</h3>
              <p className="small muted">
                The job asks for these, but your documents don't show them. Add them only if they're true.
              </p>
              <ul className="list-plain gap-list">
                {result.gaps.map((g, i) => (
                  <li key={i}>
                    <strong>{g.requirement}</strong>
                    <div className="small muted">{g.suggestion}</div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>

      <Requirements req={result.requirements} />
      <p className="small muted">
        Written by <code>{result.writer_model}</code> from {result.sources.join(", ")}. Scores come from the same
        evaluator as screening; they're a guide, not a hiring decision.
      </p>
    </div>
  );
}

function ScoreComparison({
  before,
  after,
  originalName,
}: {
  before: Evaluation | null;
  after: Evaluation | null;
  originalName: string | null;
}) {
  if (!after) return null;
  const delta = before ? after.overall_fit_score - before.overall_fit_score : null;
  return (
    <section className="score-compare" aria-label="Fit score before and after">
      <ScoreCard
        label="Before"
        evaluation={before}
        note={before ? originalName ?? "Your resume" : "Upload your current resume to see a before score"}
      />
      <div className="score-delta" aria-label={delta === null ? undefined : `Change: ${delta}`}>
        {delta === null ? "→" : `${delta > 0 ? "+" : ""}${delta}`}
      </div>
      <ScoreCard label="After" evaluation={after} note="Tailored resume" highlight />
    </section>
  );
}

function ScoreCard({
  label,
  evaluation,
  note,
  highlight,
}: {
  label: string;
  evaluation: Evaluation | null;
  note: string;
  highlight?: boolean;
}) {
  return (
    <div className={`card score-card${highlight ? " top" : ""}`}>
      <div className="pick-label">{label}</div>
      {evaluation ? (
        <>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <Score value={evaluation.overall_fit_score} />
            <RecommendationBadge value={evaluation.recommendation} />
          </div>
          <p className="small muted" style={{ margin: 0 }}>
            {evaluation.rationale}
          </p>
        </>
      ) : (
        <div className="stat-value muted">—</div>
      )}
      <div className="file">{note}</div>
    </div>
  );
}
