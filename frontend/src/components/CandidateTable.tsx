import { Fragment, useMemo, useState } from "react";
import type { CandidateResult, Recommendation } from "../api";
import CandidateFacts from "./CandidateFacts";
import { Chips, RecommendationBadge, Score, displayName } from "./Score";

const FILTERS: ("All" | Recommendation)[] = ["All", "Strong Yes", "Yes", "Maybe", "No"];

interface Props {
  results: CandidateResult[];
  onViewResume?: (candidate: CandidateResult) => void;
  resumePdfUrl?: (candidate: CandidateResult) => string;
}

export default function CandidateTable({ results, onViewResume, resumePdfUrl }: Props) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("All");
  const [open, setOpen] = useState<string | null>(null);

  const ranked = useMemo(() => results.map((r, i) => ({ ...r, rank: i + 1 })), [results]);
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ranked.filter((r) => {
      if (filter !== "All" && r.recommendation !== filter) return false;
      if (!q) return true;
      return [r.candidate_name ?? "", r.resume_file, ...r.strong_matches, ...r.gaps].some((s) =>
        s.toLowerCase().includes(q),
      );
    });
  }, [ranked, query, filter]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { All: results.length };
    results.forEach((r) => (c[r.recommendation] = (c[r.recommendation] ?? 0) + 1));
    return c;
  }, [results]);

  return (
    <div className="card" style={{ padding: 16 }}>
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search names, files or skills"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search candidates"
        />
        <select value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)} aria-label="Filter by recommendation">
          {FILTERS.map((f) => (
            <option key={f} value={f}>
              {f} ({counts[f] ?? 0})
            </option>
          ))}
        </select>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>#</th>
              <th>Candidate</th>
              <th>Fit score</th>
              <th>Recommendation</th>
              <th className="hide-sm">Gaps</th>
              <th aria-label="Expand" />
            </tr>
          </thead>
          <tbody>
            {visible.map((c) => {
              const expanded = open === c.resume_file;
              const toggle = () => setOpen(expanded ? null : c.resume_file);
              return (
                <Fragment key={c.resume_file}>
                  <tr
                    className="cand"
                    aria-expanded={expanded}
                    tabIndex={0}
                    onClick={toggle}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        toggle();
                      }
                    }}
                  >
                    <td className="rank">{c.rank}</td>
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
                    <td className="hide-sm small muted">{c.gaps.length ? `${c.gaps.length} gap${c.gaps.length > 1 ? "s" : ""}` : "None"}</td>
                    <td className="row-actions">
                      {onViewResume && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm hide-sm"
                          onClick={(e) => {
                            e.stopPropagation(); // don't also expand the row
                            onViewResume(c);
                          }}
                          onKeyDown={(e) => e.stopPropagation()}
                          aria-label={`View Resume: ${displayName(c.candidate_name)}`}
                        >
                          Resume
                        </button>
                      )}
                      <span className="chev" aria-hidden="true">
                        ›
                      </span>
                    </td>
                  </tr>
                  {expanded && (
                    <tr className="detail">
                      <td colSpan={6}>
                        <div className="detail-grid">
                          <div>
                            <h4>Strong Matches</h4>
                            <Chips items={c.strong_matches} tone="good" />
                          </div>
                          <div>
                            <h4>Gaps</h4>
                            <Chips items={c.gaps} tone="warn" />
                          </div>
                          <div>
                            <h4>Red Flags</h4>
                            <Chips items={c.red_flags} tone="bad" />
                          </div>
                        </div>
                        <div style={{ marginTop: 12 }}>
                          <CandidateFacts candidate={c} />
                        </div>
                        <h4>Rationale</h4>
                        <p style={{ margin: 0 }}>{c.rationale}</p>
                        {onViewResume && (
                          <div className="row" style={{ gap: 8, marginTop: 12 }}>
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onViewResume(c)}>
                              View Resume
                            </button>
                            {resumePdfUrl && (
                              <a className="btn btn-secondary btn-sm" href={resumePdfUrl(c)} download>
                                Download PDF
                              </a>
                            )}
                          </div>
                        )}
                        {c.truncated && (
                          <p className="small muted" style={{ marginTop: 8 }}>
                            This resume was long, so only the first part was evaluated.
                          </p>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            {!visible.length && (
              <tr>
                <td colSpan={6} className="muted">
                  No candidates match.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
