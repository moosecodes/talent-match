"""Behavior added or fixed since v0.0.1."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path

import pytest
from langchain_core.exceptions import OutputParserException

from talent_match.config import HF_ROUTER_URL, OPENAI_BASE_URL, Settings, build_llm
from talent_match.core import CandidateScreener, CandidateEvaluation
from talent_match.core.loaders import find_resumes, load_resume_text
from talent_match.core.screener import StructuredOutputError
from talent_match.core.summary import RESULT_COLUMNS, generate_selection_summary, rank_evaluations
from tests.docgen import build_dataset
from tests.fakes import FakeLLM


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    build_dataset(tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def screener(fake):
    return CandidateScreener(llm=fake, retry_delay=0)


def test_find_resumes_sorted_and_filtered(dataset):
    (dataset / "resumes" / "old.doc").write_bytes(b"legacy")
    names = [p.name for p in find_resumes(dataset / "resumes")]
    assert names == ["alice_smith.pdf", "bob_jones.docx", "carol_lee.docx"]


def test_doc_files_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="Unsupported"):
        load_resume_text(tmp_path / "x.doc")


def test_non_retryable_errors_are_not_retried(dataset):
    def boom(schema, messages):
        raise PermissionError("bad API key")

    fake = FakeLLM(boom)
    with pytest.raises(PermissionError):
        screener(fake).extract_job_requirements("job_description.pdf")
    assert len(fake.calls) == 1


def test_bad_output_retries_then_fails(dataset):
    def always_bad(schema, messages):
        raise OutputParserException("nope")

    fake = FakeLLM(always_bad)
    with pytest.raises(StructuredOutputError):
        screener(fake).extract_job_requirements("job_description.pdf")
    assert len(fake.calls) == 3


def test_empty_model_output_is_retried(dataset):
    replies = iter([None])

    def maybe_none(schema, messages):
        value = next(replies, "ok")
        return None if value is None else FakeLLM().responder(schema, messages)

    fake = FakeLLM(maybe_none)
    screener(fake).extract_job_requirements("job_description.pdf")
    assert len(fake.calls) == 2


def test_one_failed_resume_does_not_stop_the_run(dataset):
    def fail_for_bob(schema, messages):
        if schema is CandidateEvaluation and "Bob Jones" in messages[-1].content:
            raise OutputParserException("garbled")
        return FakeLLM().responder(schema, messages)

    with contextlib.redirect_stdout(io.StringIO()) as out:
        df, _ = screener(FakeLLM(fail_for_bob)).screen_candidates("job_description.pdf", "resumes")
    assert list(df["resume_file"]) == ["alice_smith.pdf", "carol_lee.docx"]
    assert "Error evaluating bob_jones.docx" in out.getvalue()


def test_empty_run_does_not_crash(dataset):
    empty = dataset / "empty"
    empty.mkdir()
    with contextlib.redirect_stdout(io.StringIO()) as out:
        df, _ = screener(FakeLLM()).screen_candidates("job_description.pdf", str(empty))
    assert df.empty and list(df.columns) == RESULT_COLUMNS
    assert "Candidates evaluated: 0" in out.getvalue()
    assert generate_selection_summary(df) == "No candidates evaluated."


def test_ties_keep_input_order():
    rows = [
        {"resume_file": f, "candidate_name": f, "overall_fit_score": 50, "recommendation": "Maybe",
         "strong_matches": "", "gaps": "", "red_flags": "", "rationale": "r"}
        for f in ["a", "b", "c"]
    ]
    assert list(rank_evaluations(rows)["resume_file"]) == ["a", "b", "c"]


def test_reasoning_effort_applies_to_the_screening_model_only():
    plain = build_llm(Settings(_env_file=None, openai_api_key="sk-1"))
    assert (plain.model_name, plain.temperature, plain.reasoning_effort) == ("gpt-5.4-mini", 0.0, None)

    s = Settings(_env_file=None, openai_api_key="sk-1", openai_model="gpt-6-luna", reasoning_effort="none")
    assert build_llm(s).reasoning_effort == "none"
    assert build_llm(s, model="gpt-5.4-mini", temperature=0.2).reasoning_effort is None  # the writer
    assert build_llm(s, model="gpt-5.4-mini", reasoning_effort="low").reasoning_effort == "low"


def test_settings_pick_provider_credentials():
    s = Settings(_env_file=None, llm_provider="openai", openai_api_key="sk-1")
    assert s.api_credentials() == ("sk-1", OPENAI_BASE_URL)
    assert s.model_name == "gpt-5.4-mini"

    h = Settings(_env_file=None, llm_provider="hf", hf_token="hf-1", hf_model="org/model")
    assert h.api_credentials() == ("hf-1", HF_ROUTER_URL)
    assert h.model_name == "org/model"

    with pytest.raises(ValueError, match="HF_TOKEN"):
        Settings(_env_file=None, llm_provider="hf").api_credentials()


def test_access_code_list_parsing():
    s = Settings(_env_file=None, access_codes=" alpha, ,beta ")
    assert s.access_code_list == ["alpha", "beta"]


def test_versions_match():
    """The app version shows in the header; keep the Python and front-end copies in sync."""
    import json
    import tomllib

    from talent_match import __version__

    root = Path(__file__).resolve().parents[1]
    assert tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"] == __version__
    assert json.loads((root / "frontend" / "package.json").read_text())["version"] == __version__
