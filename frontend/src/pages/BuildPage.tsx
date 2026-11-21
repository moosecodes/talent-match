import { useState } from "react";
import { useNavigate } from "react-router";
import { api, type AppConfig } from "../api";
import AccessGate from "../components/AccessGate";
import ExampleList from "../components/ExampleList";
import FileDrop from "../components/FileDrop";
import { ext, formatSize } from "../files";

const DOC_TYPES = [".pdf", ".docx", ".txt", ".md"];
const DOC_ACCEPT = ".pdf,.docx,.txt,.md,application/pdf,text/plain,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
type JobMode = "link" | "upload" | "paste";

export default function BuildPage() {
  return (
    <AccessGate feature="Build Resume" locked={<ExampleList title="No code? See what it makes" />}>
      {(config, code) => (
        <div className="stack" style={{ gap: 48 }}>
          <BuildForm config={config} code={code} />
          <ExampleList />
        </div>
      )}
    </AccessGate>
  );
}

function BuildForm({ config, code }: { config: AppConfig; code: string }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<JobMode>("link");
  const [jobUrl, setJobUrl] = useState("");
  const [jobText, setJobText] = useState("");
  const [jobFile, setJobFile] = useState<File | null>(null);
  const [resume, setResume] = useState<File | null>(null);
  const [documents, setDocuments] = useState<File[]>([]);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const maxBytes = config.max_file_mb * 1024 * 1024;

  const check = (f: File): string | null => {
    if (!DOC_TYPES.includes(ext(f.name))) return `${f.name}: use PDF, DOCX or TXT`;
    if (f.size > maxBytes) return `${f.name}: larger than ${config.max_file_mb} MB`;
    return null;
  };

  const pickOne = (set: (f: File) => void) => (files: File[]) => {
    const problem = check(files[0]);
    setError(problem);
    if (!problem) set(files[0]);
  };

  const addDocuments = (files: File[]) => {
    const problems = files.map(check).filter(Boolean) as string[];
    const ok = files.filter((f) => !check(f));
    setDocuments((prev) => {
      const merged = [...prev, ...ok.filter((f) => !prev.some((p) => p.name === f.name && p.size === f.size))];
      if (merged.length > config.max_build_documents) problems.push(`Only ${config.max_build_documents} extra documents fit`);
      return merged.slice(0, config.max_build_documents);
    });
    setError(problems.length ? problems.join(". ") : null);
  };

  const jobReady =
    (mode === "link" && /^https?:\/\/\S+\.\S+/.test(jobUrl.trim())) ||
    (mode === "paste" && jobText.trim().length >= 100) ||
    (mode === "upload" && !!jobFile);
  const candidateReady = !!resume || documents.length > 0;

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const { id } = await api.startBuild(code, {
        jobUrl: mode === "link" ? jobUrl.trim() : undefined,
        jobText: mode === "paste" ? jobText.trim() : undefined,
        jobFile: mode === "upload" ? jobFile : null,
        resume,
        documents,
        notes: notes.trim() || undefined,
      });
      navigate(`/builds/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <div className="stack" style={{ gap: 24, maxWidth: 760 }}>
      <div>
        <div className="eyebrow">Build Resume</div>
        <h1 style={{ fontSize: "1.8rem" }}>Tailor a resume to a job</h1>
        <p className="muted" style={{ margin: 0 }}>
          Give it a job description and everything you have about your experience. It writes the strongest resume it
          can for that job, then scores your old and new resumes the same way the screener does.
        </p>
      </div>

      <div className="alert alert-info small">
        <strong>Only your facts.</strong> The builder chooses, orders and rewords what's in your documents. It never
        adds jobs, skills, degrees or numbers you didn't give it. Anything the job wants that your documents don't show
        is listed as a gap for you to fill in, if it's true.
      </div>

      {/* ---------------------------------------------------------- job */}
      <section className="stack" style={{ gap: 8 }}>
        <label id="job-label">1. Job description</label>
        <div className="segmented" role="tablist" aria-labelledby="job-label">
          {(["link", "upload", "paste"] as JobMode[]).map((m) => (
            <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}>
              {m === "link" ? "Link" : m === "upload" ? "Upload" : "Paste text"}
            </button>
          ))}
        </div>
        {mode === "link" && (
          <>
            <input
              type="url"
              inputMode="url"
              placeholder="https://jobs.example.com/posting/123"
              value={jobUrl}
              onChange={(e) => setJobUrl(e.target.value)}
              aria-label="Job posting link"
            />
            <span className="small muted">
              Works with most company career pages. LinkedIn and Indeed need a login, so paste the text instead.
            </span>
          </>
        )}
        {mode === "upload" &&
          (jobFile ? (
            <FileList files={[jobFile]} onRemove={() => setJobFile(null)} />
          ) : (
            <FileDrop label="Drop the job description here, or click to choose" hint="PDF, DOCX or TXT" accept={DOC_ACCEPT} onFiles={pickOne(setJobFile)} />
          ))}
        {mode === "paste" && (
          <textarea
            rows={8}
            placeholder="Paste the full job posting"
            value={jobText}
            onChange={(e) => setJobText(e.target.value)}
            aria-label="Job description text"
          />
        )}
      </section>

      {/* ---------------------------------------------------- candidate */}
      <section className="stack" style={{ gap: 8 }}>
        <label>2. Your current resume</label>
        {resume ? (
          <FileList files={[resume]} onRemove={() => setResume(null)} />
        ) : (
          <FileDrop
            label="Drop your resume here, or click to choose"
            hint="PDF, DOCX or TXT · used for the 'before' score"
            accept={DOC_ACCEPT}
            onFiles={pickOne(setResume)}
          />
        )}
      </section>

      <section className="stack" style={{ gap: 8 }}>
        <label>
          3. Other documents <span className="muted small">(optional, {documents.length}/{config.max_build_documents})</span>
        </label>
        <FileDrop
          label="Add anything else about your experience"
          hint="LinkedIn profile PDF, older resumes, project write-ups, performance reviews"
          accept={DOC_ACCEPT}
          multiple
          onFiles={addDocuments}
        />
        {documents.length > 0 && (
          <FileList files={documents} onRemove={(i) => setDocuments((d) => d.filter((_, j) => j !== i))} />
        )}
      </section>

      <section className="stack" style={{ gap: 8 }}>
        <label htmlFor="notes">
          4. Anything else <span className="muted small">(optional)</span>
        </label>
        <textarea
          id="notes"
          rows={4}
          maxLength={config.max_notes_chars}
          placeholder="Skills, projects or results that aren't in your documents. These are treated as facts, so only include what's true."
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        <span className="small muted" style={{ alignSelf: "flex-end" }}>
          {notes.length}/{config.max_notes_chars}
        </span>
      </section>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="row">
        <button className="btn btn-primary" onClick={submit} disabled={!jobReady || !candidateReady || submitting}>
          {submitting ? (mode === "link" ? "Reading the job posting…" : "Uploading…") : "Build my resume"}
        </button>
        <span className="small muted">
          Writer: <code>{config.builder_model}</code> · {config.screenings_left_today} runs left today
        </span>
      </div>
    </div>
  );
}

function FileList({ files, onRemove }: { files: File[]; onRemove: (index: number) => void }) {
  return (
    <ul className="file-list">
      {files.map((f, i) => (
        <li key={`${f.name}-${f.size}-${i}`}>
          <span className="fname">{f.name}</span>
          <span className="small muted">{formatSize(f.size)}</span>
          <button type="button" className="btn btn-ghost" onClick={() => onRemove(i)} aria-label={`Remove ${f.name}`}>
            Remove
          </button>
        </li>
      ))}
    </ul>
  );
}
