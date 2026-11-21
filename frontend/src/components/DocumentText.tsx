import { useEffect, useState } from "react";

// Loads and shows a document's plain text (a resume or a job description)
export default function DocumentText({ load }: { load: () => Promise<string> }) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setText(null);
    setError(null);
    load()
      .then((t) => live && setText(t))
      .catch((e) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [load]);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (text === null)
    return (
      <div className="stack" aria-busy="true" aria-label="Loading">
        {[90, 70, 95, 60, 85, 75].map((w, i) => (
          <div key={i} className="skeleton" style={{ width: `${w}%` }} />
        ))}
      </div>
    );
  return <div className="doc-text">{text}</div>;
}
