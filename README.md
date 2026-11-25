# Talent Match – AI-Powered Resume Screening

**Live:** [talent.moosecodes.net](https://talent.moosecodes.net)

Talent Match ranks resumes against a job description. It uses a large language model with schema-validated output to pull the real requirements out of a job posting, then scores each candidate 0–100 on evidence from their resume, with strong matches, gaps, red flags, a recommendation and a short rationale.

It started as a graded project for the **Johns Hopkins University Applied Generative AI** certification: a single Python script. It's now a web app, and the original screening logic is unchanged inside it. The graded version is preserved at tag [`v0.0.1`](../../tree/v0.0.1).

| Screening demo: 200 candidates ranked against a real job description | Build Resume: an honest, tailored resume with before/after scores |
|---|---|
| ![Demo screening results](docs/images/web_demo.png) | ![Build Resume example](docs/images/web_build_resume.png) |

### How well does the scoring work?

Measured, not assumed: [`scripts/evaluate_scoring.py`](scripts/evaluate_scoring.py) scores the same resumes against the same requirements with several models. Results for the production model, `gpt-5.4-mini` ([full report and model comparison](docs/EVALUATION.md)):

| Check | Result |
|---|---|
| Same resume scored 3 times: identical score | 73% of pairs (recommendation never changed) |
| Juniors (≤ 2 years) recommended for a "3+ years" role | 0 of 19 |
| Candidates outside the US recommended for a US-based role | 0 of 14 |
| Agrees with hand labels on clear-cut fits and non-fits | 20 of 21 |

The comparison chose the production model. `gpt-4o-mini`, the original course model, shuts down on January 14, 2027. `gpt-5.4-mini` matched its accuracy and separates fits from non-fits much more sharply (average 83 vs. 20, against 85 vs. 45). OpenAI's suggested replacement, `gpt-6-luna`, is cheaper but rated four clear fits "Maybe".

---

## What it does

1. **Extracts structured requirements** from a job description PDF: core skills with related tools, nice-to-haves, and hard constraints (clearance, location, work authorization, years).
2. **Evaluates every resume** (PDF or DOCX) against those requirements and returns a validated `CandidateEvaluation`: fit score, recommendation (`Strong Yes` / `Yes` / `Maybe` / `No`), strong matches, gaps, red flags and rationale.
3. **Ranks and reports**: sorted results, a top-3 summary, and CSV export.

### In the web app

- **Demo**: real results for the course's three job descriptions screened against 200 fictional resumes, pre-computed so they load instantly and cost nothing. You can read each job description and resume alongside its score.
- **Live screening** (with an access code): upload a job description and up to 25 resumes, then watch requirements and scores stream in as each resume is evaluated.
- Sortable, searchable results with per-candidate detail and CSV download.
- **Build Resume** (with an access code): give it a job description (link, file or pasted text) plus your resume and any other documents about your experience, and it writes the strongest honest resume for that job. You get a before/after fit score from the same evaluator, PDF (three styles) and Word downloads, what changed, and the job's requirements your documents don't show.

### Recruiter access codes

The admin (the code in `ACCESS_CODES`) creates personal codes at `/admin`, each with a note such as "Jane Doe, Acme". A code unlocks live screening and Build Resume but not the admin page, and can be disabled or deleted at any time. Each code has an invite link (`/?code=…`) that records the visit even if the recruiter only looks at the free demo. The admin page shows visits, screenings, builds, last use and IP addresses per code; repeat visits from the same IP within 30 minutes count once. Codes and their log are stored in SQLite under `DATA_DIR`, and the site tells visitors that code use is recorded.

### Build Resume only uses your facts

The writer may choose, order and reword what's in your documents, but not add to it. Code then checks its output against the sources: roles at employers, schools and certifications that aren't in your documents are removed, and numbers that don't appear in them are flagged for you to check. Requirements you don't meet are listed as gaps to fill in only if they're true.

---

## Architecture

```mermaid
flowchart TD
    A[Job Description PDF] --> B[PyPDFLoader]
    B --> C[Text Normalization]
    C --> D[LLM + Structured Output<br/>JobRequirements Schema]

    E[Resumes<br/>PDF/DOCX] --> G[Document Loaders<br/>PyPDF/Docx2txt]
    G --> H[Text Normalization]

    D --> I[Job Requirements<br/>Core Skills + Constraints]
    H --> J[Resume Text]

    I --> K[LLM + Structured Output<br/>CandidateEvaluation Schema<br/>parallel, one call per resume]
    J --> K

    K --> L[Evaluation Results<br/>Score + Matches + Gaps]
    L --> M[Ranking<br/>Sorted by Fit Score]
    M --> N[CSV Export]
    M --> O[Top 3 Summary]
    M --> P[Web UI<br/>live progress over SSE]

    style D fill:#e1f5ff
    style K fill:#e1f5ff
    style I fill:#fff4e1
    style L fill:#fff4e1
    style N fill:#e8f5e9
    style O fill:#e8f5e9
    style P fill:#e8f5e9
```

```
talent_match/
├── core/              # The graded screening logic (unchanged behavior)
│   ├── schemas.py     #   Pydantic models: SkillGroup, JobRequirements, CandidateEvaluation
│   ├── prompts.py     #   System and user prompts, scoring guidance
│   ├── loaders.py     #   PDF/DOCX loading and text normalization
│   ├── screener.py    #   CandidateScreener: extract → evaluate → rank
│   └── summary.py     #   Ranking, top-candidates summary, CSV
├── builder/           # Build Resume
│   ├── builder.py     #   Profile → tailored resume → fact checks → before/after scores
│   ├── prompts.py     #   Writer prompts (facts from the candidate's documents only)
│   ├── schemas.py     #   CandidateProfile, ResumeContent, TailoredResume
│   ├── fetch.py       #   Safe job-posting fetcher (SSRF guards, JSON-LD JobPosting)
│   └── render.py      #   PDF (ReportLab), DOCX and plain-text layouts
├── cli.py             # `python -m talent_match`
├── config.py          # Settings from environment variables
└── web/               # FastAPI app
    ├── app.py         #   API routes, security headers, serves the React build
    ├── pipeline.py    #   One screening run (shared by live runs and the demo build)
    ├── jobs.py        #   Background jobs with progress events
    ├── uploads.py     #   File validation and text extraction
    ├── limits.py      #   Admin code check and rate limits
    ├── codes.py       #   Recruiter codes and their usage log (SQLite)
    └── demo_data/     #   Pre-computed demo results
frontend/              # React + TypeScript (Vite)
src/candidate_screener.py   # Original entry point, still works
tests/                 # pytest suite, including v0.0.1 compatibility tests
deploy/                # Docker Compose, Caddy config, deploy scripts
```

### Design decisions

- **Structured outputs**: Pydantic schemas with LangChain's `with_structured_output()`, so every response is valid and typed.
- **Targeted retries**: only bad or missing structured output is retried, with a stricter prompt and a short backoff. API errors such as a bad key fail fast.
- **Evidence-based prompts**: the model may only claim matches the resume supports; anything uncertain is a gap.
- **Deterministic settings**: temperature 0, stable ranking for ties, files processed in name order.
- **Graded logic is pinned**: `tests/test_v001_compat.py` runs against fixtures captured from the original v0.0.1 script and checks every prompt, the extracted text, rankings, summary, CSV and console output.

---

## Quickstart

### 1. Install

```bash
conda env create -f environment.yml && conda activate talent-match
# or: python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
```

### 2. Configure

```bash
cp .env.example .env   # then set OPENAI_API_KEY
```

To use Hugging Face instead, set `LLM_PROVIDER=hf`, `HF_TOKEN` and `HF_MODEL`. It uses the Hugging Face router's OpenAI-compatible API.

### 3a. Run from the command line

The original assignment command still works:

```bash
cd src
python candidate_screener.py
```

Or with options from the repo root:

```bash
python -m talent_match --job path/to/job.pdf --resumes path/to/resumes/ --output rankings.csv --workers 4
```

The sample job descriptions and resumes from the course aren't included in the repository. Put them in `src/job_descriptions/` and `Candidate_Resumes/` (or `candidates/Candidate_Resumes.zip`), or point `--job` and `--resumes` at your own files.

`sample_data/resumes/` has 200 fictional resumes (junior, mid-level and senior, PDF and DOCX) that you can screen right away, for example `--resumes sample_data/resumes`. The demo uses these.

### Demo data

| Script | What it does |
|---|---|
| `scripts/generate_resumes.py` | Writes the 200 resumes in `sample_data/` from the specs in it and `scripts/resume_specs.py` (`--render` re-lays them out without API calls) |
| `scripts/build_demo.py` | Screens all 200 resumes against each job and saves the results the demo shows |
| `scripts/build_examples.py` | Runs Build Resume on three sample candidates for the public examples |
| `scripts/evaluate_scoring.py` | Measures scoring consistency, hard requirements and label agreement across models |
| `scripts/replace_placeholder_names.py` | Gives the course's template resumes dummy names in place of "First Last" (not used by the demo) |

### 3b. Run the web app

```bash
cd frontend && npm ci && npm run build && cd ..
echo "ACCESS_CODES=local-dev" >> .env
uvicorn talent_match.web.app:app_factory --factory --reload
# open http://127.0.0.1:8000
```

For front-end development, run `npm run dev` in `frontend/` (http://localhost:5173, proxies `/api` to port 8000).

### Tests

```bash
python -m pytest
```

The tests use a fake model, so they need no API key or network.

---

## Command-line output

The original assignment's console output and CSV, still produced by `python candidate_screener.py`:

![Terminal Output](docs/images/terminal_output.png)

![Terminal Output](docs/images/terminal_output_2.png)

![CSV Output](docs/images/csv_output.png)

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/config` | Limits, model, whether live screening is on |
| `GET` | `/api/demo`, `/api/demo/{id}`, `/api/demo/{id}/csv` | Pre-computed demo results |
| `POST` | `/api/access` | Check an access code (records a visit for recruiter codes) |
| `POST` | `/api/admin/check` | Check an admin code |
| `GET`, `POST` | `/api/admin/codes` | List or create recruiter codes (admin code in `X-Access-Code`) |
| `GET`, `PATCH`, `DELETE` | `/api/admin/codes/{id}` | Usage detail; rename or disable; delete |
| `POST` | `/api/screenings` | Start a screening (multipart: `job_description`, `resumes[]`; header `X-Access-Code`) |
| `GET` | `/api/screenings/{id}` | Status and results |
| `GET` | `/api/screenings/{id}/events` | Live progress (Server-Sent Events) |
| `GET` | `/api/screenings/{id}/csv` | Results as CSV |
| `POST` | `/api/builds` | Start a resume build (multipart: one of `job_url`, `job_text`, `job_file`; `resume`, `documents[]`, `notes`; header `X-Access-Code`) |
| `GET` | `/api/builds/{id}`, `/api/builds/{id}/events` | Status and result; live progress (SSE) |
| `GET` | `/api/builds/{id}/resume.pdf?style=modern\|classic\|compact`, `/api/builds/{id}/resume.docx` | Downloads |

Interactive docs: `/api/docs`.

---

## Security, privacy and cost

- Recruiter codes log the time, event, IP address and browser of each use, and the site says so wherever codes are entered. Delete a code to delete its history.
- Live screening and Build Resume need an access code, because each run calls a paid model API. They share the hourly and daily limits.
- Job links are fetched by the server, so only public http(s) addresses on standard ports are allowed, checked again on every redirect, with time and size limits. Pages that need a login or JavaScript (LinkedIn, Indeed) won't load; paste the text instead.
- Limits per run: 25 resumes, 5 MB per file, long resumes truncated. Limits per IP: 5 screenings an hour and 10 wrong codes per 15 minutes. The server also has a daily budget. All of these are configurable.
- Files are checked by content, not just extension. They're written to a private temp folder only long enough to extract text, then deleted. Results are held in memory for an hour and never written to disk or logs.
- The container runs as a non-root user on a read-only filesystem, with all capabilities dropped. It's reachable only through Caddy.
- Strict security headers, including a Content-Security-Policy.

## Limitations and responsible use

- **Scores support a human reviewer. They are not hiring decisions.** LLM judgments can be wrong, inconsistent or biased.
- The model sees the full resume text, including names. Don't use this for real hiring without a bias review, and never ask it to infer protected characteristics.
- **Prompt injection**: a resume could contain text aimed at the model. Outputs are schema-validated, but scores could still be influenced.
- English-language resumes only. Scanned (image-only) PDFs have no extractable text and are rejected.
- Screening and build results live in memory, so they reset when the server restarts.
- **About the demo data**: the 200 demo resumes are synthetic. An LLM wrote them from the specs in `scripts/generate_resumes.py` (some deliberately strong or weak fits for the demo jobs), and another LLM scored them. That shows the system working end to end, but it doesn't prove accuracy on real candidates; the evaluation's labels are also the author's own.
- **Hiring law**: automated resume screening is regulated in places. New York City's Local Law 144 requires bias audits and candidate notice for automated employment decision tools, and the EU AI Act treats AI used in hiring as high-risk. This project is a demonstration, not a compliant hiring tool.
- Build Resume's PDFs use the standard PDF fonts, which cover English and Western European characters; other scripts (for example Chinese) don't render. The Word download doesn't have this limit.

---

## Roadmap

- [x] Parallel processing
- [x] CLI options
- [x] Unit tests
- [x] Web interface
- [x] Build Resume: honest resume tailoring with fact checks
- [x] Scoring evaluation and model comparison
- [ ] Cost tracking per screening run
- [ ] Optional name redaction before evaluation
- [ ] Highlight the resume passages that support each match
- [ ] Vector search for matching across large candidate pools

---

## Docs

- [Scoring evaluation](docs/EVALUATION.md)
- [Usage examples](docs/EXAMPLES.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Contributing](docs/CONTRIBUTING.md)

## License

MIT. See [LICENSE.md](LICENSE.md).

## Author

**Moosecodes**
