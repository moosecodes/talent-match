import type { CandidateResult } from "../api";
import { Chips, RecommendationBadge, Score, displayName } from "./Score";

// Mirrors generate_selection_summary(): the top pick plus up to two runners-up
export default function TopPicks({ results }: { results: CandidateResult[] }) {
  const picks = results.slice(0, 3);
  if (!picks.length) return null;
  return (
    <div className="grid-3">
      {picks.map((c, i) => (
        <article key={c.resume_file} className={`card pick${i === 0 ? " top" : ""}`}>
          <div className="pick-label">{i === 0 ? "Top pick" : `Runner-up #${i}`}</div>
          <div className="pick-head">
            <div style={{ minWidth: 0 }}>
              <div className="pick-name">{displayName(c.candidate_name)}</div>
              <div className="file">{c.resume_file}</div>
            </div>
            <RecommendationBadge value={c.recommendation} />
          </div>
          <Score value={c.overall_fit_score} />
          <Chips items={c.strong_matches.slice(0, 6)} tone="good" />
          <p className="small muted" style={{ margin: 0 }}>
            {c.rationale}
          </p>
        </article>
      ))}
    </div>
  );
}
