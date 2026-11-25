import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, type CandidateResult, type Demo, type DemoSummary } from "../api";
import ExampleList from "../components/ExampleList";
import JobListingsDialog from "../components/JobListingsDialog";
import ResumeDialog from "../components/ResumeDialog";
import Results from "../components/Results";

export default function DemoPage() {
  const { demoId } = useParams();
  const navigate = useNavigate();
  const [demos, setDemos] = useState<DemoSummary[] | null>(null);
  const [demo, setDemo] = useState<Demo | null>(null);
  const [error, setError] = useState<string | null>(null);
  // null: closed; "": the list of listings; an id: that job's description
  const [jobView, setJobView] = useState<string | null>(null);
  const [resume, setResume] = useState<CandidateResult | null>(null);

  useEffect(() => {
    api.demos().then(setDemos).catch((e) => setError(e.message));
  }, []);

  const activeId = demoId ?? demos?.[0]?.id;

  useEffect(() => {
    if (!activeId) return;
    setDemo(null);
    api.demo(activeId).then(setDemo).catch((e) => setError(e.message));
  }, [activeId]);

  return (
    <>
      <div className="section-head" style={{ marginBottom: 20 }}>
        <div>
          <div className="eyebrow">Demo</div>
          <h1 style={{ marginBottom: 8 }}>Sample Screening Results</h1>
          <p className="muted" style={{ margin: 0, maxWidth: "48em" }}>
            Real model output for the job descriptions supplied with the course assignment, screened against 200
            fictional junior, mid-level and senior candidates generated for this demo. Results were computed ahead of
            time so the demo is instant and free.
          </p>
        </div>
        <div className="row">
          <button type="button" className="btn btn-secondary" onClick={() => setJobView("")} disabled={!demos?.length}>
            Job Listings
          </button>
          <Link to="/screen" className="btn btn-primary">
            Screen Your Own
          </Link>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {demos && demos.length === 0 && <div className="alert alert-info">No demo data has been generated yet.</div>}

      {demos && demos.length > 1 && (
        <div className="tabs" role="tablist" aria-label="Job descriptions">
          {demos.map((d) => (
            <button
              key={d.id}
              role="tab"
              className="tab"
              aria-selected={d.id === activeId}
              onClick={() => navigate(`/demo/${d.id}`)}
            >
              {d.title}
            </button>
          ))}
        </div>
      )}

      {!demo && !error && demos?.length !== 0 && <Loading />}

      {demo && (
        <Results
          result={demo}
          jobFile={demo.job_file}
          csvUrl={api.demoCsvUrl(demo.id)}
          meta={<span className="small muted">Model: {demo.model}</span>}
          onViewJob={() => setJobView(demo.id)}
          onViewResume={setResume}
          resumePdfUrl={(c) => api.demoResumePdfUrl(demo.id, c.resume_file)}
        />
      )}

      {jobView !== null && demos && (
        <JobListingsDialog
          key={jobView}
          demos={demos}
          initialId={jobView || null}
          onClose={() => setJobView(null)}
          onShowResults={(id) => {
            setJobView(null);
            navigate(`/demo/${id}`);
            window.scrollTo({ top: 0 });
          }}
        />
      )}

      {resume && demo && <ResumeDialog demoId={demo.id} candidate={resume} onClose={() => setResume(null)} />}

      <div style={{ marginTop: 48 }}>
        <ExampleList title="Build Resume Examples: Tailoring a Candidate's Resume to These Jobs" />
      </div>
    </>
  );
}

function Loading() {
  return (
    <div className="stack" aria-busy="true" aria-label="Loading">
      <div className="skeleton" style={{ height: 80 }} />
      <div className="skeleton" style={{ height: 220 }} />
      <div className="skeleton" style={{ height: 320 }} />
    </div>
  );
}
