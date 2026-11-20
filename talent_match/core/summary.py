"""Ranking, the top-candidates summary, and CSV export."""

from __future__ import annotations

import pandas as pd

RESULT_COLUMNS = [
    "resume_file",
    "candidate_name",
    "overall_fit_score",
    "recommendation",
    "strong_matches",
    "gaps",
    "red_flags",
    "rationale",
]


def rank_evaluations(evaluations: list[dict]) -> pd.DataFrame:
    """Results sorted by fit score, highest first (ties keep input order)."""
    df = pd.DataFrame(evaluations, columns=RESULT_COLUMNS)
    if df.empty:
        return df
    return df.sort_values("overall_fit_score", ascending=False, kind="stable").reset_index(drop=True)


def _text(value) -> str | None:
    """Missing values come back from pandas as NaN, which is truthy."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return value


def generate_selection_summary(df: pd.DataFrame) -> str:
    """Generate a markdown summary of top candidates."""
    if len(df) == 0:
        return "No candidates evaluated."

    top = df.head(1).to_dict(orient="records")[0]
    runner_ups = df.iloc[1:3].to_dict(orient="records")

    def _format_candidate(row, label):
        name = _text(row.get("candidate_name")) or "Unknown"
        return f"""### {label}: {name} ({row.get('resume_file')})
- **Fit score:** {row.get('overall_fit_score')} / 100
- **Recommendation:** {row.get('recommendation')}
- **Strong matches:** {_text(row.get('strong_matches')) or '—'}
- **Gaps:** {_text(row.get('gaps')) or '—'}
- **Red flags:** {_text(row.get('red_flags')) or '—'}
- **Rationale:** {_text(row.get('rationale')) or '—'}
"""

    summary = _format_candidate(top, "Top Pick")
    for i, runner_up in enumerate(runner_ups, start=1):
        summary += "\n" + _format_candidate(runner_up, f"Runner-up #{i}")

    return summary


def results_csv(df: pd.DataFrame) -> str:
    return df.to_csv(index=False)


def export_results(df: pd.DataFrame, output_path: str = "candidate_rankings.csv"):
    """Export results to CSV."""
    df.to_csv(output_path, index=False)
    print(f"\n✓ Results exported to: {output_path}")
