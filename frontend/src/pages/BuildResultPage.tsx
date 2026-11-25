import { useEffect, useReducer } from "react";
import { Link, useParams } from "react-router";
import { api, type BuildResult, type JobRequirements } from "../api";
import BuildResultView from "../components/BuildResultView";
import Requirements from "../components/Requirements";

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
          Build a Resume
        </Link>
      </div>
    );
  }

  if (state.phase === "done" && state.result) {
    return (
      <BuildResultView
        result={state.result}
        pdfUrl={(style) => api.buildPdfUrl(buildId, style)}
        docxUrl={api.buildDocxUrl(buildId)}
        title="Your tailored resume"
        keepNote="Kept on the server for about an hour. Download it to keep it."
        action={
          <Link to="/build" className="btn btn-secondary">
            Build Another
          </Link>
        }
      />
    );
  }

  const current = STEPS.findIndex((s) => s.stage === state.stage);
  return (
    <div className="stack" style={{ gap: 24 }}>
      <div>
        <div className="eyebrow">Build Resume</div>
        <h1 style={{ marginBottom: 0 }}>Tailoring your resume</h1>
      </div>
      {state.phase === "failed" ? (
        <div className="alert alert-error">
          {state.error} <Link to="/build">Try Again</Link>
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
