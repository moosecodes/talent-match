"""Pre-computed demo screenings (built by scripts/build_demo.py)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DEMO_DIR = Path(__file__).parent / "demo_data"
EXAMPLES_DIR = DEMO_DIR / "builds"
# A PDF of every demo resume (scripts/generate_resumes.py --pdf-copies)
DEMO_PDF_DIR = Path(__file__).resolve().parents[2] / "sample_data" / "pdf"  # Build Resume examples (scripts/build_examples.py)


@lru_cache
def load_demos() -> dict[str, dict]:
    demos = {}
    for path in sorted(DEMO_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        demos[data["id"]] = data
    return demos


def demo_index() -> list[dict]:
    return [
        {
            "id": d["id"],
            "title": d["title"],
            "job_file": d["job_file"],
            "candidates": d["stats"]["evaluated"],
            "top_score": d["stats"]["top_score"],
            "model": d["model"],
            "generated_at": d["generated_at"],
        }
        for d in load_demos().values()
    ]


@lru_cache
def load_examples() -> dict[str, dict]:
    examples = {}
    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        examples[data["id"]] = data
    return examples


def example_index() -> list[dict]:
    def score(evaluation):
        return evaluation["overall_fit_score"] if evaluation else None

    return [
        {
            "id": e["id"],
            "name": e["name"],
            "job_title": e["job_title"],
            "blurb": e["blurb"],
            "before": score(e["before"]),
            "after": score(e["after"]),
        }
        for e in load_examples().values()
    ]
