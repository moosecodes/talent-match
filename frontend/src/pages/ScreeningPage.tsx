import { useEffect, useReducer } from "react";
import { Link, useParams } from "react-router";
import { api, type CandidateResult, type JobRequirements, type ResumeError, type ScreeningResult } from "../api";
import Requirements from "../components/Requirements";
import Results from "../components/Results";
import { RecommendationBadge, Score, displayName } from "../components/Score";

interface State {
  phase: "connecting" | "extracting" | "evaluating" | "done" | "failed" | "missing";
  total: number;
  completed: number;
  requirements: JobRequirements | null;
  partial: CandidateResult[];
  errors: ResumeError[];
  result: ScreeningResult | null;
  error: string | null;
}

type Action =
  | { type: "status"; total: number }
  | { type: "requirements"; data: JobRequirements }
  | { type: "candidate"; data: CandidateResult & { completed: number; total: number } }
  | { type: "candidate_error"; data: ResumeError & { completed: number; total: number } }
  | { type: "done"; data: ScreeningResult }
  | { type: "failed"; error: string }
  | { type: "missing"; error: string };

const initial: State = {
  phase: "connecting",
  total: 0,
  completed: 0,
  requirements: null,
  partial: [],
  errors: [],
  result: null,
  error: null,
};

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "status":
      return { ...state, phase: "extracting", total: action.total };
    case "requirements":
      return { ...state, phase: "evaluating", requirements: action.data };
    case "candidate":
      if (state.partial.some((c) => c.resume_file === action.data.resume_file)) return state;
      return { ...state, completed: action.data.completed, total: action.data.total, partial: [...state.partial, action.data] };
    case "candidate_error":
      if (state.errors.some((c) => c.resume_file === action.data.resume_file)) return state;
      return { ...state, completed: action.data.completed, total: action.data.total, errors: [...state.errors, action.data] };
    case "done":
      return { ...state, phase: "done", result: action.data, completed: state.total };
    case "failed":
      return { ...state, phase: "failed", error: action.error };
    case "missing":
      return { ...state, phase: "missing", error: action.error };
  }
}

export default function ScreeningPage() {
  const { jobId = "" } = useParams();
  const [state, dispatch] = useReducer(reducer, initial);

  useEffect(() => {
    const source = new EventSource(api.screeningEventsUrl(jobId));
    const on = (name: string, fn: (data: never) => void) =>
      source.addEventListener(name, (e) => fn(JSON.parse((e as MessageEvent).data) as never));

    on("status", (d: { total: number }) => dispatch({ type: "status", total: d.total }));
    on("requirements", (d: JobRequirements) => dispatch({ type: "requirements", data: d }));
    on("candidate", (d: CandidateResult & { completed: number; total: number }) => dispatch({ type: "candidate", data: d }));
    on("candidate_error", (d: ResumeError & { completed: number; total: number }) => dispatch({ type: "candidate_error", data: d }));
    on("done", (d: ScreeningResult) => dispatch({ type: "done", data: d }));
    on("failed", (d: { error: string }) => dispatch({ type: "failed", error: d.error }));
    source.addEventListener("end", () => source.close());
    source.onerror = () => {
      // A 404 (expired or unknown id) closes the stream; ask the API why
      if (source.readyState === EventSource.CLOSED) {
        api.screening(jobId).catch((e) => dispatch({ type: "missing", error: e.message }));
      }
    };
    return () => source.close();
  }, [jobId]);

  if (state.phase === "missing") {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>Screening not found</h1>
        <p className="muted">{state.error}</p>
        <Link to="/screen" className="btn btn-primary">
          Start a new screening
        </Link>
      </div>
    );
  }

  if (state.phase === "done" && state.result) {
    return (
      <>
        <div className="section-head" style={{ marginBottom: 20 }}>
          <div>
            <div className="eyebrow">Screening complete</div>
            <h1 style={{ marginBottom: 0 }}>Results</h1>
          </div>
          <Link to="/screen" className="btn btn-secondary">
            New screening
          </Link>
        </div>
        <Results result={state.result} csvUrl={api.screeningCsvUrl(jobId)} />
        <p className="small muted" style={{ marginTop: 24 }}>
          These results are deleted from the server after about an hour. Download the CSV to keep them.
        </p>
      </>
    );
  }

  const pct = state.total ? Math.round((state.completed / state.total) * 100) : 0;
  const live = [...state.partial].sort((a, b) => b.overall_fit_score - a.overall_fit_score);
  const step = (name: State["phase"][]) => (name.includes(state.phase) ? "active" : "");

  return (
    <div className="stack" style={{ gap: 24 }}>
      <div>
        <div className="eyebrow">Screening in progress</div>
        <h1 style={{ marginBottom: 0 }}>Evaluating candidates</h1>
      </div>

      {state.phase === "failed" ? (
        <div className="alert alert-error">
          {state.error} <Link to="/screen">Try again</Link>
        </div>
      ) : (
        <div className="card stack">
          <ol className="steps">
            <li className={state.requirements ? "done" : step(["connecting", "extracting"])}>
              <span className="dot">{state.requirements ? "✓" : ""}</span> Extract job requirements
            </li>
            <li className={state.phase === "evaluating" ? "active" : ""}>
              <span className="dot" /> Evaluate resumes{state.total ? ` (${state.completed}/${state.total})` : ""}
            </li>
            <li>
              <span className="dot" /> Rank candidates
            </li>
          </ol>
          <div className="progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ width: `${pct}%` }} />
          </div>
        </div>
      )}

      {state.requirements && <Requirements req={state.requirements} />}

      {live.length > 0 && (
        <section className="card" aria-live="polite">
          <h3>Scored so far</h3>
          <table className="table">
            <tbody>
              {live.map((c) => (
                <tr key={c.resume_file}>
                  <td>
                    <div className="name">{displayName(c.candidate_name)}</div>
                    <div className="file">{c.resume_file}</div>
                  </td>
                  <td>
                    <Score value={c.overall_fit_score} />
                  </td>
                  <td>
                    <RecommendationBadge value={c.recommendation} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
