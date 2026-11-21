import type { JobRequirements } from "../api";
import { Chips } from "./Score";

interface Props {
  req: JobRequirements;
  jobFile?: string;
  onViewJob?: () => void;
}

export default function Requirements({ req, jobFile, onViewJob }: Props) {
  return (
    <section className="card" aria-labelledby="req-title">
      <div className="req-head">
        <div className="eyebrow">Stage 1 · Extracted job requirements</div>
        {onViewJob && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={onViewJob}>
            View job description
          </button>
        )}
      </div>
      <h3 id="req-title" style={{ marginBottom: 4 }}>
        {req.title || "Role not specified"}
      </h3>
      <p className="muted small">
        Seniority: <strong>{req.seniority || "Unknown"}</strong>
        {jobFile ? <> · from {jobFile}</> : null}
      </p>
      <div className="req-grid">
        <div>
          <h4 className="small muted">Core skills ({req.core_skills.length})</h4>
          <ol className="skill-list">
            {req.core_skills.map((group, i) => (
              <li key={`${group.core_skill}-${i}`}>
                <strong>
                  {i + 1}. {group.core_skill}
                </strong>
                {group.additional_skills.length > 0 && (
                  <div className="related">
                    <Chips items={group.additional_skills} />
                  </div>
                )}
              </li>
            ))}
          </ol>
        </div>
        <div className="stack">
          <div>
            <h4 className="small muted">Hard constraints</h4>
            {req.must_have_constraints.length ? (
              <ul className="list-plain">
                {req.must_have_constraints.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            ) : (
              <span className="muted small">None found</span>
            )}
          </div>
          <div>
            <h4 className="small muted">Nice to have</h4>
            <Chips items={req.nice_to_have} empty="None listed" />
          </div>
        </div>
      </div>
    </section>
  );
}
