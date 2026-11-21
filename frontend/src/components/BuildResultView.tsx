import { useState } from "react";
import type { BuildResult, Evaluation, PdfStyle } from "../api";
import Requirements from "./Requirements";
import ResumePreview from "./ResumePreview";
import { RecommendationBadge, Score } from "./Score";

interface Props {
  result: BuildResult;
  pdfUrl: (style: PdfStyle) => string;
  docxUrl: string;
  eyebrow?: string;
  title: string;
  intro?: React.ReactNode;
  action?: React.ReactNode;
  keepNote?: string;
}

// A finished resume build: scores, preview, downloads, changes and gaps.
// Used for live builds and for the public examples.
export default function BuildResultView({ result, pdfUrl, docxUrl, eyebrow = "Build Resume", title, intro, action, keepNote }: Props) {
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
          <div className="eyebrow">{eyebrow}</div>
          <h1 style={{ marginBottom: intro ? 8 : 0 }}>{title}</h1>
          {intro && (
            <p className="muted" style={{ margin: 0, maxWidth: "48em" }}>
              {intro}
            </p>
          )}
        </div>
        {action}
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
              <a className="btn btn-primary" href={pdfUrl(style)} download>
                PDF
              </a>
              <a className="btn btn-secondary" href={docxUrl} download>
                Word
              </a>
              <button type="button" className="btn btn-ghost" onClick={copy}>
                {copied ? "Copied" : "Copy text"}
              </button>
            </div>
            {keepNote && (
              <p className="small muted" style={{ margin: 0 }}>
                {keepNote}
              </p>
            )}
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
