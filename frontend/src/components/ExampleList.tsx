import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, type ExampleSummary } from "../api";

// Pre-computed Build Resume runs anyone can open, no access code needed
export default function ExampleList({ title = "See example builds" }: { title?: string }) {
  const [examples, setExamples] = useState<ExampleSummary[]>([]);

  useEffect(() => {
    api.examples().then(setExamples).catch(() => setExamples([]));
  }, []);

  if (!examples.length) return null;
  return (
    <section className="stack" style={{ gap: 12 }}>
      <h2 style={{ fontSize: "1.2rem", margin: 0 }}>{title}</h2>
      <div className="example-grid">
        {examples.map((e) => (
          <Link key={e.id} to={`/build/examples/${e.id}`} className="card example-card">
            <div className="pick-label">{e.job_title}</div>
            <div className="pick-name">{e.name}</div>
            <div className="example-scores" aria-label={`Fit score ${e.before ?? "unknown"} to ${e.after ?? "unknown"}`}>
              <span>{e.before ?? "—"}</span>
              <span aria-hidden="true">→</span>
              <strong>{e.after ?? "—"}</strong>
            </div>
            <p className="small muted" style={{ margin: 0 }}>
              {e.blurb}
            </p>
          </Link>
        ))}
      </div>
    </section>
  );
}
