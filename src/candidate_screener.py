"""
AI-Powered Candidate Screening System

Original entry point from the Johns Hopkins Applied Generative AI assignment.
The logic now lives in the ``talent_match`` package; this file keeps the
original way of running it working:

    cd src
    python candidate_screener.py

The graded version of this file is preserved at git tag v0.0.1.

Author: Moosecodes
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from talent_match.cli import main  # noqa: E402
from talent_match.core import (  # noqa: E402,F401  (re-exported for old imports)
    CandidateEvaluation,
    CandidateScreener,
    JobRequirements,
    SkillGroup,
    export_results,
    generate_selection_summary,
)

if __name__ == "__main__":
    results_df, job_requirements = main()
