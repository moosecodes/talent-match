"""Pre-compute Build Resume examples for the public demo (no access code needed).

Runs the real builder on a few sample candidates against the demo jobs and
saves the results to talent_match/web/demo_data/builds/. Needs OPENAI_API_KEY.

    python scripts/build_examples.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from talent_match.builder.builder import ResumeBuilder, SourceDoc, run_build  # noqa: E402
from talent_match.builder.render import resume_filename  # noqa: E402
from talent_match.config import build_llm, get_settings  # noqa: E402
from talent_match.core.loaders import load_resume_text  # noqa: E402
from talent_match.core.screener import CandidateScreener  # noqa: E402
from talent_match.web.demo import DEMO_DIR, EXAMPLES_DIR  # noqa: E402

RESUMES = ROOT / "sample_data" / "resumes"

# id: (candidate, demo job, extra notes from the "candidate", why it's included)
EXAMPLES = {
    "liam-doherty-ai-engineer": (
        "Liam Doherty", "ai-engineer", None,
        "A full-stack engineer who has shipped LLM features, reframed for a senior AI engineering role.",
    ),
    "hana-yoshida-lead-ai-developer": (
        "Hana Yoshida", "senior-lead-ai-developer",
        "I also set up OpenAI usage dashboards to track token spend per customer in 2025.",
        "A close fit: commercial real estate AI experience, plus a note added in the form.",
    ),
    "rosa-ibarra-lead-ai-developer": (
        "Rosa Ibarra", "senior-lead-ai-developer", None,
        "An adjacent candidate. The builder improves the framing but won't invent agentic or cloud work.",
    ),
}


def find_resume(name: str) -> Path:
    for ext in (".pdf", ".docx"):
        if (path := RESUMES / resume_filename(name, ext)).exists():
            return path
    raise SystemExit(f"No resume for {name}")


def main() -> None:
    settings = get_settings()
    builder = ResumeBuilder(
        screener=CandidateScreener(llm=build_llm(settings)),
        writer=CandidateScreener(llm=build_llm(settings, model=settings.builder_model_name,
                                               temperature=settings.builder_temperature)),
        writer_model=settings.builder_model_name,
    )
    EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for example_id, (name, job_id, notes, blurb) in EXAMPLES.items():
        demo = json.loads((DEMO_DIR / f"{job_id}.json").read_text())
        path = find_resume(name)
        print(f"{example_id}: {path.name} -> {demo['title']} ...", flush=True)
        result = run_build(builder, demo["job_text"],
                           [SourceDoc(name=path.name, text=load_resume_text(path), is_resume=True)], notes)
        out = {
            "id": example_id,
            "blurb": blurb,
            "job_id": job_id,
            "job_title": demo["title"],
            "notes": notes,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **result,
        }
        (EXAMPLES_DIR / f"{example_id}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
        before = result["before"]["overall_fit_score"] if result["before"] else "—"
        after = result["after"]["overall_fit_score"] if result["after"] else "—"
        print(f"  {before} -> {after}; warnings: {len(result['warnings'])}")


if __name__ == "__main__":
    main()
