"""The refactored code must behave like the graded v0.0.1 script.

Fixtures in tests/fixtures/v0_0_1 were produced by running the original code
(scripts/capture_v001_fixtures.py). Intentional differences are listed in
KNOWN_DIFFERENCES and applied to the fixtures explicitly, so any other change
fails here.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path

import pytest

from talent_match import cli
from talent_match.core import CandidateScreener, JobRequirements
from talent_match.core.summary import generate_selection_summary, rank_evaluations
from tests.docgen import RESUMES, build_dataset
from tests.fakes import FakeLLM

FIXTURES = Path(__file__).parent / "fixtures" / "v0_0_1"

# Bug fixes made on purpose since v0.0.1:
KNOWN_DIFFERENCES = {
    # A missing candidate name printed as "nan" instead of "Unknown"
    "summary_nan_name": ("Runner-up #2: nan (", "Runner-up #2: Unknown ("),
}


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    build_dataset(tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def make_screener(fake=None):
    return CandidateScreener(llm=fake or FakeLLM(), retry_delay=0)


def test_prompts_match_v001(dataset):
    fake = FakeLLM()
    screener = make_screener(fake)
    req = screener.extract_job_requirements("job_description.pdf")
    for name in sorted(RESUMES):
        screener.evaluate_candidate(Path("resumes") / name, req)

    expected = json.loads(fixture("calls.json"))
    actual = [{"schema": s, "system": sy, "user": u} for s, sy, u in fake.calls]
    assert actual == expected


def test_retry_prompt_matches_v001(dataset):
    from langchain_core.exceptions import OutputParserException

    attempts = {"n": 0}

    def flaky(schema, messages):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise OutputParserException("bad json")
        return FakeLLM().responder(schema, messages)

    fake = FakeLLM(flaky)
    make_screener(fake).extract_job_requirements("job_description.pdf")
    actual = [{"schema": s, "system": sy, "user": u} for s, sy, u in fake.calls]
    assert actual == json.loads(fixture("retry_calls.json"))


def test_extracted_requirements_match_v001(dataset):
    req = make_screener().extract_job_requirements("job_description.pdf")
    assert req == JobRequirements.model_validate_json(fixture("requirements.json"))


def test_resume_text_matches_v001(dataset):
    screener = make_screener()
    texts = {name: screener.load_resume(Path("resumes") / name) for name in sorted(RESUMES)}
    assert texts == json.loads(fixture("resume_texts.json"))


def test_evaluation_rows_match_v001(dataset):
    screener = make_screener()
    req = screener.extract_job_requirements("job_description.pdf")
    rows = {name: screener.evaluate_candidate(Path("resumes") / name, req) for name in sorted(RESUMES)}
    assert rows == json.loads(fixture("evaluation_rows.json"))


def test_csv_matches_v001(dataset):
    rows = json.loads(fixture("evaluation_rows.json")).values()
    assert rank_evaluations(list(rows)).to_csv(index=False) == fixture("candidate_rankings.csv")


def test_summary_matches_v001_except_known_fix(dataset):
    rows = json.loads(fixture("evaluation_rows.json")).values()
    old, new = KNOWN_DIFFERENCES["summary_nan_name"]
    expected = fixture("summary.md").replace(old, new)
    assert generate_selection_summary(rank_evaluations(list(rows))) == expected


def _without_processing_lines(text: str) -> tuple[list[str], list[str]]:
    """v0.0.1 processed files in filesystem order; now they're sorted by name."""
    keep, processed = [], []
    for line in text.splitlines():
        if "] Processing: " in line:
            processed.append(line.split("Processing: ", 1)[1])
        else:
            keep.append(line)
    return keep, processed


def test_cli_console_output_matches_v001(dataset):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.main(
            ["--job", "job_description.pdf", "--resumes", "resumes", "--output", "candidate_rankings.csv"],
            screener=make_screener(),
        )
    old, new = KNOWN_DIFFERENCES["summary_nan_name"]
    expected = fixture("console.txt").replace(old, new)

    got_lines, got_files = _without_processing_lines(buf.getvalue())
    exp_lines, exp_files = _without_processing_lines(expected)
    assert got_lines == exp_lines
    assert got_files == sorted(exp_files)
    assert Path("candidate_rankings.csv").read_text() == fixture("candidate_rankings.csv")


def test_parallel_workers_give_same_results(dataset):
    df1, _ = make_screener().screen_candidates("job_description.pdf", "resumes", workers=1)
    with contextlib.redirect_stdout(io.StringIO()):
        df4, _ = make_screener().screen_candidates("job_description.pdf", "resumes", workers=4)
    assert df1.equals(df4)


def test_legacy_entry_point_still_importable():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "src" / "candidate_screener.py"
    spec = importlib.util.spec_from_file_location("legacy_candidate_screener", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.CandidateScreener is CandidateScreener
    assert callable(module.main)


def test_no_import_time_side_effects(tmp_path):
    # v0.0.1 required an API key and rewrote os.environ at import time
    import subprocess
    import sys

    code = (
        "import os, json; before = dict(os.environ); "
        "import talent_match.core, talent_match.cli, talent_match.web.app; "
        "print(json.dumps(before == dict(os.environ)))"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENAI", "HF_", "LLM_"))}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env,
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "true"
