# Talent Match – AI-Powered Resume Screening

**Live:** [talent.moosecodes.net](https://talent.moosecodes.net)

Talent Match ranks resumes against a job description. It uses a large language model with schema-validated output to pull the real requirements out of a job posting, then scores each candidate 0–100 on evidence from their resume, with strong matches, gaps, red flags, a recommendation and a short rationale.

It started as a graded project for the **Johns Hopkins University Applied Generative AI** certification: a single Python script. It's now a web app, and the original screening logic is unchanged inside it. The graded version is preserved at tag [`v0.0.1`](../../tree/v0.0.1).

---

## What it does

1. **Extracts structured requirements** from a job description PDF: core skills with related tools, nice-to-haves, and hard constraints (clearance, location, work authorization, years).
2. **Evaluates every resume** (PDF or DOCX) against those requirements and returns a validated `CandidateEvaluation`: fit score, recommendation (`Strong Yes` / `Yes` / `Maybe` / `No`), strong matches, gaps, red flags and rationale.
3. **Ranks and reports**: sorted results, a top-3 summary, and CSV export.

### In the web app

- **Demo**: real results for the course's sample job descriptions and resumes, pre-computed so they load instantly and cost nothing.
- **Live screening** (with an access code): upload a job description and up to 25 resumes, then watch requirements and scores stream in as each resume is evaluated.
- Sortable, searchable results with per-candidate detail and CSV download.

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
├── cli.py             # `python -m talent_match`
├── config.py          # Settings from environment variables
└── web/               # FastAPI app
    ├── app.py         #   API routes, security headers, serves the React build
    ├── pipeline.py    #   One screening run (shared by live runs and the demo build)
    ├── jobs.py        #   Background jobs with progress events
    ├── uploads.py     #   File validation and text extraction
    ├── limits.py      #   Access codes and rate limits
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

## Sample output

**Console**

![Terminal Output](docs/images/terminal_output.png)

![Terminal Output](docs/images/terminal_output_2.png)

**CSV**

![CSV Output](docs/images/csv_output.png)

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/config` | Limits, model, whether live screening is on |
| `GET` | `/api/demo`, `/api/demo/{id}`, `/api/demo/{id}/csv` | Pre-computed demo results |
| `POST` | `/api/access` | Check an access code |
| `POST` | `/api/screenings` | Start a screening (multipart: `job_description`, `resumes[]`; header `X-Access-Code`) |
| `GET` | `/api/screenings/{id}` | Status and results |
| `GET` | `/api/screenings/{id}/events` | Live progress (Server-Sent Events) |
| `GET` | `/api/screenings/{id}/csv` | Results as CSV |

Interactive docs: `/api/docs`.

---

## Security, privacy and cost

- Live screening needs an access code, because each run calls a paid model API.
- Limits per run: 25 resumes, 5 MB per file, long resumes truncated. Limits per IP: 5 screenings an hour and 10 wrong codes per 15 minutes. The server also has a daily budget. All of these are configurable.
- Files are checked by content, not just extension. They're written to a private temp folder only long enough to extract text, then deleted. Results are held in memory for an hour and never written to disk or logs.
- The container runs as a non-root user on a read-only filesystem, with all capabilities dropped. It's reachable only through Caddy.
- Strict security headers, including a Content-Security-Policy.

## Limitations and responsible use

- **Scores support a human reviewer. They are not hiring decisions.** LLM judgments can be wrong, inconsistent or biased.
- The model sees the full resume text, including names. Don't use this for real hiring without a bias review, and never ask it to infer protected characteristics.
- **Prompt injection**: a resume could contain text aimed at the model. Outputs are schema-validated, but scores could still be influenced.
- English-language resumes only. Scanned (image-only) PDFs have no extractable text and are rejected.
- Screening state lives in memory, so it resets when the server restarts.

---

## Roadmap

- [x] Parallel processing
- [x] CLI options
- [x] Unit tests
- [x] Web interface
- [ ] Cost tracking per screening run
- [ ] Optional name redaction before evaluation
- [ ] Highlight the resume passages that support each match
- [ ] Vector search for matching across large candidate pools

---

## Docs

- [Usage examples](docs/EXAMPLES.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Contributing](docs/CONTRIBUTING.md)

## License

MIT. See [LICENSE.md](LICENSE.md).

## Author

**Moosecodes**
