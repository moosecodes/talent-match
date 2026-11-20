"""Pre-computed demo screenings (built by scripts/build_demo.py)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DEMO_DIR = Path(__file__).parent / "demo_data"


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
