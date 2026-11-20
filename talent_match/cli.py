"""Command-line interface: the original v0.0.1 workflow, now with options.

    python -m talent_match                      # same defaults as the assignment
    python -m talent_match --job jd.pdf --resumes ./resumes --output out.csv
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

from talent_match.core.screener import CandidateScreener
from talent_match.core.summary import export_results, generate_selection_summary

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_JOB = ROOT_DIR / "src" / "job_descriptions" / "Job_Description_Artificial Intelligence Engineer.pdf"
DEFAULT_RESUMES_ZIP = ROOT_DIR / "candidates" / "Candidate_Resumes.zip"
DEFAULT_RESUMES_DIR = ROOT_DIR / "Candidate_Resumes"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="talent_match", description="AI-powered resume screening.")
    p.add_argument("--job", default=str(DEFAULT_JOB), help="Job description PDF")
    p.add_argument("--resumes", default=str(DEFAULT_RESUMES_DIR), help="Folder of PDF/DOCX resumes")
    p.add_argument(
        "--zip", default=str(DEFAULT_RESUMES_ZIP),
        help="ZIP to extract next to --resumes if that folder doesn't exist yet",
    )
    p.add_argument("--output", default="candidate_rankings.csv", help="CSV output path")
    p.add_argument("--model", default=None, help="Model name (default: OPENAI_MODEL or HF_MODEL)")
    p.add_argument("--temperature", type=float, default=0)
    p.add_argument("--workers", type=int, default=1, help="Resumes to evaluate in parallel")
    return p.parse_args(argv)


def main(argv: list[str] | None = None, screener: CandidateScreener | None = None):
    """Main execution function."""
    args = parse_args(argv)
    resumes_dir = Path(args.resumes)

    if not Path(args.job).is_file():
        sys.exit(f"Job description not found: {args.job}")

    # Extract resumes if needed
    if not resumes_dir.exists():
        if not Path(args.zip).is_file():
            sys.exit(f"Resume folder not found: {resumes_dir} (and no ZIP at {args.zip})")
        print("Extracting resumes from ZIP...")
        with zipfile.ZipFile(args.zip, "r") as zip_ref:
            zip_ref.extractall(resumes_dir.parent)

    if screener is None:
        screener = CandidateScreener(model=args.model, temperature=args.temperature)

    screening_results, job_req = screener.screen_candidates(
        job_description_path=args.job,
        resumes_directory=str(resumes_dir),
        workers=args.workers,
    )

    print("\n" + "=" * 80)
    print("TOP CANDIDATES")
    print("=" * 80)
    print(generate_selection_summary(screening_results))

    export_results(screening_results, args.output)
    return screening_results, job_req


if __name__ == "__main__":
    main()
