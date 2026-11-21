import type { CandidateResult } from "../api";
import CandidateFacts from "./CandidateFacts";
import { Chips, RecommendationBadge, Score, displayName } from "./Score";

// How many candidates the web page highlights. The graded text summary
// (generate_selection_summary in talent_match/core) still lists the top three.
export const TOP_PICKS = 3;

// The top pick plus up to two runners-up
export default function TopPicks({
  results,
  onViewResume,
}: {
  results: CandidateResult[];
  onViewResume?: (candidate: CandidateResult) => void;
}) {
  const picks = results.slice(0, TOP_PICKS);
  if (!picks.length) return null;
  return (
    <div className="picks-grid">
      {picks.map((c, i) => (
        <article key={c.resume_file} className={`card pick${i === 0 ? " top" : ""}`}>
          <div className="pick-label">{i === 0 ? "Top pick" : `Runner-up #${i}`}</div>
          <div className="pick-head">
            <div style={{ minWidth: 0 }}>
              <div className="pick-name">{displayName(c.candidate_name)}</div>
              {onViewResume ? (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm pick-action"
                  title={c.resume_file}
                  onClick={() => onViewResume(c)}
                >
                  View resume
                </button>
              ) : (
                <div className="file">{c.resume_file}</div>
              )}
            </div>
            <RecommendationBadge value={c.recommendation} />
          </div>
          <Score value={c.overall_fit_score} />
          <CandidateFacts candidate={c} />
          <Chips items={c.strong_matches.slice(0, 6)} tone="good" />
          <p className="small muted" style={{ margin: 0 }}>
            {c.rationale}
          </p>
        </article>
      ))}
    </div>
  );
}
