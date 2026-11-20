"""Pre-compute the public demo by running real screenings on the sample data.

Visitors see these results instantly, without an access code or API cost.
Needs OPENAI_API_KEY (or HF settings) in .env and the sample data unpacked:

    python scripts/build_demo.py              # all demos
    python scripts/build_demo.py ai-engineer  # just one
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from talent_match.config import build_llm, get_settings  # noqa: E402
from talent_match.core.loaders import find_resumes, load_pdf_text, load_resume_text  # noqa: E402
from talent_match.core.screener import CandidateScreener  # noqa: E402
from talent_match.web.demo import DEMO_DIR  # noqa: E402
from talent_match.web.pipeline import ResumeInput, run_screening, truncate  # noqa: E402

JOBS_DIR = ROOT / "src" / "job_descriptions"
RESUMES_DIR = ROOT / "Candidate_Resumes"

# Only the job descriptions supplied with the course assignment
DEMOS = {
    "ai-engineer": "Job_Description_Artificial Intelligence Engineer.pdf",
    "ai-ml-engineer": "Job_Description_AI_ML Engineer.pdf",
    "senior-lead-ai-developer": "Job_Desription_Senior_Lead AI Developer.pdf",
}


def main(selected: list[str]) -> None:
    settings = get_settings()
    screener = CandidateScreener(llm=build_llm(settings))
    resumes = [
        ResumeInput(p.name, *truncate(load_resume_text(p), settings.max_resume_chars))
        for p in find_resumes(RESUMES_DIR)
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
        }
        (DEMO_DIR / f"{demo_id}.json").write_text(json.dumps(out, indent=2) + "\n")
        print(f"  done in {time.time() - started:.0f}s: {result['stats']}")


if __name__ == "__main__":
    unknown = set(sys.argv[1:]) - set(DEMOS)
    if unknown:
        sys.exit(f"Unknown demo(s): {', '.join(sorted(unknown))}. Choose from {', '.join(DEMOS)}")
    main(sys.argv[1:])
