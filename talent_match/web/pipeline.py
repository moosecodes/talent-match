"""One screening run for the web app, built on the graded core.

Used by live screenings (talent_match.web.jobs) and to pre-compute the demo
(scripts/build_demo.py), so both go through exactly the same code.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Callable

from talent_match.core.screener import CandidateScreener, StructuredOutputError, evaluation_row
from talent_match.core.summary import generate_selection_summary, rank_evaluations, results_csv

Event = Callable[[str, dict], None]


@dataclass
class ResumeInput:
    name: str  # display file name, unique within a run
    text: str
    truncated: bool = False


def truncate(text: str, limit: int) -> tuple[str, bool]:
    return (text, False) if len(text) <= limit else (text[:limit], True)


def run_screening(
    screener: CandidateScreener,
    job_text: str,
    resumes: list[ResumeInput],
    workers: int = 4,
    on_event: Event | None = None,
) -> dict:
    """Extract requirements, evaluate every resume, rank. Returns the full result."""
    emit = on_event or (lambda kind, data: None)

    requirements = screener.extract_requirements_from_text(job_text)
    emit("requirements", requirements.model_dump())

    evaluations: dict[str, dict] = {}
    errors: list[dict] = []

    def evaluate(resume: ResumeInput):
        return resume, screener.evaluate_resume_text(resume.text, requirements)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(evaluate, r): r for r in resumes}
        for done, future in enumerate(as_completed(futures), 1):
            resume = futures[future]
            try:
                _, evaluation = future.result()
            except StructuredOutputError:
                error = {"resume_file": resume.name, "error": "The model's answer didn't match the schema after 3 attempts."}
                errors.append(error)
                emit("candidate_error", {**error, "completed": done, "total": len(resumes)})
                continue
            item = {"resume_file": resume.name, "truncated": resume.truncated, **evaluation.model_dump()}
            evaluations[resume.name] = item
            emit("candidate", {**item, "completed": done, "total": len(resumes)})

    # Rank exactly as the CLI does, in upload order for ties
    rows = [
        evaluation_row(r.name, _as_model(evaluations[r.name]))
        for r in resumes if r.name in evaluations
    ]
    df = rank_evaluations(rows)
    ranked = [evaluations[name] for name in df["resume_file"]] if not df.empty else []

    result = {
        "requirements": requirements.model_dump(),
        "results": ranked,
        "errors": errors,
        "summary_markdown": generate_selection_summary(df),
        "csv": results_csv(df),
        "stats": {
            "evaluated": len(ranked),
            "failed": len(errors),
            "top_score": int(df["overall_fit_score"].max()) if ranked else None,
            "average_score": round(float(df["overall_fit_score"].mean()), 1) if ranked else None,
        },
    }
    emit("done", {k: v for k, v in result.items() if k != "csv"})
    return result


def _as_model(item: dict):
    from talent_match.core.schemas import CandidateEvaluation

    return CandidateEvaluation.model_validate(
        {k: v for k, v in item.items() if k not in ("resume_file", "truncated")}
    )
