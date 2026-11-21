"""Pre-compute the public demo by running real screenings on the sample data.

Visitors see these results instantly, without an access code or API cost.
Resumes come from Candidate_Resumes/ (the course's samples, see
scripts/replace_placeholder_names.py) and sample_data/resumes/ (made by
scripts/generate_resumes.py). Needs OPENAI_API_KEY (or HF settings) in .env:

    python scripts/build_demo.py                    # all demos
    python scripts/build_demo.py ai-engineer        # just one
    python scripts/build_demo.py --documents-only   # refresh only the job/resume
                                                    # text shown in the UI (no API calls)
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langchain_community.document_loaders import Docx2txtLoader  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from talent_match.config import build_llm, get_settings  # noqa: E402
from talent_match.core.loaders import find_resumes, load_pdf_text, load_resume_text  # noqa: E402
from talent_match.core.screener import CandidateScreener  # noqa: E402
from talent_match.web.demo import DEMO_DIR  # noqa: E402
from talent_match.web.pipeline import ResumeInput, run_screening, truncate  # noqa: E402

JOBS_DIR = ROOT / "src" / "job_descriptions"
RESUMES_DIRS = [ROOT / "sample_data" / "resumes"]

# Only the job descriptions supplied with the course assignment
DEMOS = {
    "ai-engineer": "Job_Description_Artificial Intelligence Engineer.pdf",
    "ai-ml-engineer": "Job_Description_AI_ML Engineer.pdf",
    "senior-lead-ai-developer": "Job_Desription_Senior_Lead AI Developer.pdf",
}


def readable_text(path: Path) -> str:
    """Text for people to read in the demo, keeping line breaks.

    Display only: the model is given the normalized text from
    talent_match.core.loaders, which this doesn't change.
    """
    if path.suffix.lower() == ".pdf":
        pages = [page.extract_text(extraction_mode="layout") for page in PdfReader(path).pages]
    else:
        pages = [d.page_content for d in Docx2txtLoader(str(path)).load()]
    out: list[str] = []
    for page in pages:
        for line in page.replace("&nbsp;", " ").splitlines():
            line = re.sub(r"\s+", " ", line).strip()
            if line or (out and out[-1]):  # at most one blank line in a row
                out.append(line)
        out.append("")
    return "\n".join(out).strip()


def all_resumes() -> dict[str, Path]:
    """Every demo resume by file name, sorted by name across both folders."""
    found: dict[str, Path] = {}
    for folder in RESUMES_DIRS:
        for path in find_resumes(folder):
            if path.name in found:
                sys.exit(f"Two resumes are named {path.name!r}; rename one.")
            found[path.name] = path
    return dict(sorted(found.items(), key=lambda kv: kv[0].lower()))


def documents(job_file: str, resume_files: list[str]) -> dict:
    paths = all_resumes()
    return {
        "job_text": readable_text(JOBS_DIR / job_file),
        "resume_texts": {name: readable_text(paths[name]) for name in resume_files},
    }


def refresh_documents(selected: list[str]) -> None:
    for demo_id in selected or DEMOS:
        path = DEMO_DIR / f"{demo_id}.json"
        data = json.loads(path.read_text())
        files = [r["resume_file"] for r in data["results"]] + [e["resume_file"] for e in data["errors"]]
        data.update(documents(data["job_file"], files))
        path.write_text(json.dumps(data, indent=2) + "\n")
        print(f"{demo_id}: job description and {len(files)} resumes")


def main(selected: list[str]) -> None:
    settings = get_settings()
    screener = CandidateScreener(llm=build_llm(settings))
    resumes = [
        ResumeInput(p.name, *truncate(load_resume_text(p), settings.max_resume_chars))
        for p in all_resumes().values()
    ]
    DEMO_DIR.mkdir(parents=True, exist_ok=True)

    for demo_id in selected or DEMOS:
        job_file = DEMOS[demo_id]
        job_text, _ = truncate(load_pdf_text(JOBS_DIR / job_file), settings.max_job_chars)
        started = time.time()
        print(f"{demo_id}: screening {len(resumes)} resumes against {job_file} ...")

        def progress(kind, data):
            if kind in ("candidate", "candidate_error"):
                print(f"  {data['completed']}/{data['total']} {data['resume_file']}"
                      + (" (failed)" if kind == "candidate_error" else f" {data['overall_fit_score']}"))

        result = run_screening(screener, job_text, resumes, settings.workers_per_screening, progress)
        title = result["requirements"].get("title") or Path(job_file).stem
        out = {
            "id": demo_id,
            "title": title,
            "job_file": job_file,
            "model": settings.model_name,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **result,
            **documents(job_file, [r.name for r in resumes]),
        }
        (DEMO_DIR / f"{demo_id}.json").write_text(json.dumps(out, indent=2) + "\n")
        print(f"  done in {time.time() - started:.0f}s: {result['stats']}")


if __name__ == "__main__":
    args = sys.argv[1:]
    docs_only = "--documents-only" in args
    selected = [a for a in args if a != "--documents-only"]
    unknown = set(selected) - set(DEMOS)
    if unknown:
        sys.exit(f"Unknown demo(s): {', '.join(sorted(unknown))}. Choose from {', '.join(DEMOS)}")
    (refresh_documents if docs_only else main)(selected)
