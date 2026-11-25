import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, type Example } from "../api";
import BuildResultView from "../components/BuildResultView";
import ExampleList from "../components/ExampleList";

export default function ExamplePage() {
  const { exampleId = "" } = useParams();
  const [example, setExample] = useState<Example | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setExample(null);
    setError(null);
    api.example(exampleId).then(setExample).catch((e) => setError(e.message));
    window.scrollTo({ top: 0 });
  }, [exampleId]);

  if (error) {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>Example not found</h1>
        <p className="muted">{error}</p>
        <Link to="/build" className="btn btn-primary">
          Build Resume
        </Link>
      </div>
    );
  }
  if (!example) return <div className="skeleton" style={{ height: 320 }} aria-busy="true" aria-label="Loading" />;

  return (
    <div className="stack" style={{ gap: 40 }}>
      <BuildResultView
        result={example}
        pdfUrl={(style) => api.examplePdfUrl(example.id, style)}
        docxUrl={api.exampleDocxUrl(example.id)}
        eyebrow="Build Resume · Example"
        title={`${example.name} → ${example.job_title}`}
        intro={
          <>
            {example.blurb} The input was {example.name.split(" ")[0]}'s resume from the{" "}
            <Link to={`/demo/${example.job_id}`}>demo</Link>
            {example.notes ? <> plus a note: “{example.notes}”</> : null}. Pre-computed, so it's free to view.
          </>
        }
        action={
          <Link to="/build" className="btn btn-primary">
            Build Your Own
          </Link>
        }
      />
      <ExampleList title="More examples" />
    </div>
  );
}
