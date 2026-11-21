import type { CandidateResult, ScreeningResult } from "../api";
import CandidateTable from "./CandidateTable";
import Requirements from "./Requirements";
import TopPicks from "./TopPicks";

interface Props {
  result: ScreeningResult;
  jobFile?: string;
  csvUrl?: string;
  meta?: React.ReactNode;
  onViewJob?: () => void;
  onViewResume?: (candidate: CandidateResult) => void;
  resumePdfUrl?: (candidate: CandidateResult) => string;
}

export default function Results({ result, jobFile, csvUrl, meta, onViewJob, onViewResume, resumePdfUrl }: Props) {
  const { stats } = result;
  return (
    <div className="stack" style={{ gap: 32 }}>
      <div className="stats">
        <Stat label="Candidates evaluated" value={stats.evaluated} />
        <Stat label="Top score" value={stats.top_score ?? "—"} />
        <Stat label="Average score" value={stats.average_score ?? "—"} />
        <Stat label="Recommended (Yes+)" value={result.results.filter((r) => r.recommendation === "Strong Yes" || r.recommendation === "Yes").length} />
      </div>

      {result.results.length > 0 && (
        <section>
          <div className="section-head">
            <div>
              <div className="eyebrow">Stage 3 · Ranking</div>
              <h2>Top candidates</h2>
            </div>
          </div>
          <TopPicks results={result.results} onViewResume={onViewResume} resumePdfUrl={resumePdfUrl} />
        </section>
      )}

      <Requirements req={result.requirements} jobFile={jobFile} onViewJob={onViewJob} />

      <section>
        <div className="section-head">
          <div>
            <div className="eyebrow">Stage 2 · Evaluations</div>
            <h2>All candidates</h2>
          </div>
          <div className="row">
            {meta}
            {csvUrl && (
              <a className="btn btn-secondary" href={csvUrl} download>
                Download CSV
              </a>
            )}
          </div>
        </div>
        <CandidateTable results={result.results} onViewResume={onViewResume} resumePdfUrl={resumePdfUrl} />
      </section>

      {result.errors.length > 0 && (
        <div className="alert alert-warn">
          <strong>Not evaluated:</strong>{" "}
          {result.errors.map((e) => `${e.resume_file} (${e.error})`).join("; ")}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}
