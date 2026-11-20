import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, savedCode, type AppConfig } from "../api";
import FileDrop from "../components/FileDrop";

const RESUME_TYPES = [".pdf", ".docx"];

function ext(name: string) {
  const i = name.lastIndexOf(".");
  return i < 0 ? "" : name.slice(i).toLowerCase();
}

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function ScreenPage() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [code, setCode] = useState(savedCode.get());
  const [unlocked, setUnlocked] = useState(false);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.config().then(setConfig).catch((e) => setError(e.message));
  }, []);

  // Re-validate a code remembered from earlier in this tab
  useEffect(() => {
    const remembered = savedCode.get();
    if (!remembered || !config?.live_enabled) return;
    api
      .checkCode(remembered)
      .then(() => setUnlocked(true))
      .catch(() => savedCode.clear());
  }, [config?.live_enabled]);

  if (!config) return error ? <div className="alert alert-error">{error}</div> : null;

  if (!config.live_enabled) {
    return (
      <div className="card" style={{ maxWidth: 560 }}>
        <h1 style={{ fontSize: "1.6rem" }}>Live screening is off</h1>
        <p className="muted">This deployment only shows pre-computed results.</p>
        <Link to="/demo" className="btn btn-primary">
          See the demo
        </Link>
      </div>
    );
  }

  if (!unlocked) {
    const submit = async (e: React.FormEvent) => {
      e.preventDefault();
      setChecking(true);
      setError(null);
      try {
        await api.checkCode(code);
        savedCode.set(code.trim());
        setUnlocked(true);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setChecking(false);
      }
    };
    return (
      <form className="card stack" style={{ maxWidth: 520 }} onSubmit={submit}>
        <div>
          <div className="eyebrow">Live screening</div>
          <h1 style={{ fontSize: "1.6rem" }}>Enter your access code</h1>
          <p className="muted" style={{ margin: 0 }}>
            Live screening calls a paid model API, so it needs an access code. If you don't have one, the{" "}
            <Link to="/demo">demo</Link> shows real results for sample data.
          </p>
        </div>
        <div className="stack" style={{ gap: 6 }}>
          <label htmlFor="code">Access code</label>
          <input id="code" type="password" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} required />
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        <div>
          <button className="btn btn-primary" disabled={checking || !code.trim()}>
            {checking ? "Checking…" : "Continue"}
          </button>
        </div>
      </form>
    );
  }

  return <UploadForm config={config} code={savedCode.get() || code.trim()} />;
}

function UploadForm({ config, code }: { config: AppConfig; code: string }) {
  const navigate = useNavigate();
  const [job, setJob] = useState<File | null>(null);
  const [resumes, setResumes] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const maxBytes = config.max_file_mb * 1024 * 1024;

  const addResumes = (files: File[]) => {
    const problems: string[] = [];
    const ok = files.filter((f) => {
      if (!RESUME_TYPES.includes(ext(f.name))) {
        problems.push(`${f.name}: only PDF and DOCX are supported`);
        return false;
      }
      if (f.size > maxBytes) {
        problems.push(`${f.name}: larger than ${config.max_file_mb} MB`);
        return false;
      }
      return true;
    });
    setResumes((prev) => {
      const seen = new Set(prev.map((f) => `${f.name}:${f.size}`));
      const merged = [...prev, ...ok.filter((f) => !seen.has(`${f.name}:${f.size}`))];
      if (merged.length > config.max_resumes) problems.push(`Only the first ${config.max_resumes} resumes were kept`);
      return merged.slice(0, config.max_resumes);
    });
    setError(problems.length ? problems.join(". ") : null);
  };

  const setJobFile = (files: File[]) => {
    const f = files[0];
    if (ext(f.name) !== ".pdf") return setError("The job description must be a PDF.");
    if (f.size > maxBytes) return setError(`The job description is larger than ${config.max_file_mb} MB.`);
    setError(null);
    setJob(f);
  };

  const submit = async () => {
    if (!job || !resumes.length) return;
    setSubmitting(true);
    setError(null);
    try {
      const { id } = await api.startScreening(code, job, resumes);
      navigate(`/screenings/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <div className="stack" style={{ gap: 24, maxWidth: 760 }}>
      <div>
        <div className="eyebrow">Live screening</div>
        <h1 style={{ fontSize: "1.8rem" }}>Screen resumes</h1>
        <p className="muted" style={{ margin: 0 }}>
          Up to {config.max_resumes} resumes, {config.max_file_mb} MB each. Files are read once and deleted; results
          are kept for {config.result_ttl_minutes} minutes. Model: <code>{config.model}</code>.
        </p>
      </div>

      <div className="stack" style={{ gap: 8 }}>
        <label>1. Job description</label>
        {job ? (
          <ul className="file-list">
            <li>
              <span className="fname">{job.name}</span>
              <span className="small muted">{formatSize(job.size)}</span>
              <button className="btn btn-ghost" onClick={() => setJob(null)} aria-label={`Remove ${job.name}`}>
                Remove
              </button>
            </li>
          </ul>
        ) : (
          <FileDrop label="Drop the job description here, or click to choose" hint="PDF only" accept=".pdf,application/pdf" onFiles={setJobFile} />
        )}
      </div>

      <div className="stack" style={{ gap: 8 }}>
        <label>
          2. Resumes{" "}
          <span className="muted small">
            ({resumes.length}/{config.max_resumes})
          </span>
        </label>
        <FileDrop
          label="Drop resumes here, or click to choose"
          hint="PDF or DOCX · you can add more than one"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          multiple
          onFiles={addResumes}
        />
        {resumes.length > 0 && (
          <ul className="file-list">
            {resumes.map((f, i) => (
              <li key={`${f.name}-${f.size}-${i}`}>
                <span className="fname">{f.name}</span>
                <span className="small muted">{formatSize(f.size)}</span>
                <button
                  className="btn btn-ghost"
                  onClick={() => setResumes((r) => r.filter((_, j) => j !== i))}
                  aria-label={`Remove ${f.name}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="row">
        <button className="btn btn-primary" onClick={submit} disabled={!job || !resumes.length || submitting}>
          {submitting ? "Uploading…" : `Screen ${resumes.length || ""} resume${resumes.length === 1 ? "" : "s"}`}
        </button>
        <span className="small muted">{config.screenings_left_today} screenings left today on this server</span>
      </div>
    </div>
  );
}
