"""The candidate screener: the three-stage pipeline from the v0.0.1 assignment.

1. Extract structured job requirements from a job description PDF
2. Evaluate each resume against those requirements
3. Rank candidates by fit score
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional, Type, TypeVar

import pandas as pd
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from talent_match.core import prompts
from talent_match.core.loaders import find_resumes, load_pdf_text, load_resume_text
from talent_match.core.schemas import CandidateEvaluation, JobRequirements
from talent_match.core.summary import rank_evaluations

T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(RuntimeError):
    """The model did not return output matching the schema after all retries."""


class _EmptyOutput(Exception):
    """The model answered without calling the output tool."""


# Only these are worth retrying with the "fix your JSON" prompt. API errors
# (auth, rate limits, timeouts) are handled by the OpenAI client or surfaced.
RETRYABLE = (OutputParserException, ValidationError, _EmptyOutput)


def evaluation_row(resume_file: str, evaluation: CandidateEvaluation) -> dict:
    """Flatten an evaluation into one results row (same columns as the CSV)."""
    return {
        "resume_file": resume_file,
        "candidate_name": evaluation.candidate_name,
        "overall_fit_score": evaluation.overall_fit_score,
        "recommendation": evaluation.recommendation,
        "strong_matches": ", ".join(evaluation.strong_matches),
        "gaps": ", ".join(evaluation.gaps),
        "red_flags": ", ".join(evaluation.red_flags),
        "rationale": evaluation.rationale,
    }


class CandidateScreener:
    """Main application class for AI-powered candidate screening."""

    def __init__(
        self,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        llm=None,
        retry_delay: float = 1.0,
    ):
        """Use the given chat model, or build one from settings (see talent_match.config)."""
        if llm is None:
            from talent_match.config import build_llm, get_settings

            llm = build_llm(get_settings(), model=model, temperature=temperature)
        self.llm = llm
        self.retry_delay = retry_delay

    # ------------------------------------------------------------------ LLM
    def call_structured(
        self,
        schema: Type[T],
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 2,
    ) -> T:
        """Force schema-compliant output, retrying with a stricter prompt on bad output."""
        structured_llm = self.llm.with_structured_output(schema)
        last_err: Exception | None = None
        prompt_for_retry = user_prompt

        for attempt in range(max_retries + 1):
            if attempt:
                time.sleep(self.retry_delay * attempt)
            try:
                result = structured_llm.invoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=prompt_for_retry),
                ])
                if result is None:
                    raise _EmptyOutput("model returned no structured output")
                return result
            except RETRYABLE as e:
                last_err = e
                prompt_for_retry = user_prompt + prompts.RETRY_SUFFIX

        raise StructuredOutputError(
            f"Structured output failed after {max_retries + 1} attempts: {last_err}"
        ) from last_err

    # ---------------------------------------------------------- Stage 1
    def extract_requirements_from_text(self, job_text: str) -> JobRequirements:
        return self.call_structured(
            schema=JobRequirements,
            system_prompt=prompts.JOB_SYSTEM_PROMPT,
            user_prompt=prompts.job_extraction_prompt(job_text),
        )

    def extract_job_requirements(self, job_description_path: str) -> JobRequirements:
        """Extract structured job requirements from a PDF job description."""
        return self.extract_requirements_from_text(load_pdf_text(job_description_path))

    # ---------------------------------------------------------- Stage 2
    def load_resume(self, resume_path: Path) -> str:
        """Load and normalize text from a resume file (PDF or DOCX)."""
        return load_resume_text(resume_path)

    def evaluate_resume_text(self, resume_text: str, job_requirements: JobRequirements) -> CandidateEvaluation:
        return self.call_structured(
            schema=CandidateEvaluation,
            system_prompt=prompts.CANDIDATE_SYSTEM_PROMPT,
            user_prompt=prompts.candidate_evaluation_prompt(job_requirements, resume_text),
        )

    def evaluate_candidate(self, resume_path: Path, job_requirements: JobRequirements) -> Optional[dict]:
        """Evaluate one resume. Returns None (and prints why) if it can't be read or scored."""
        try:
            resume_text = self.load_resume(resume_path)
        except Exception as e:
            print(f"Error loading {resume_path.name}: {e}")
            return None

        try:
            evaluation = self.evaluate_resume_text(resume_text, job_requirements)
        except StructuredOutputError as e:
            print(f"Error evaluating {resume_path.name}: {e}")
            return None

        return evaluation_row(resume_path.name, evaluation)

    # ---------------------------------------------------------- Stage 3
    def screen_candidates(
        self,
        job_description_path: str,
        resumes_directory: str,
        workers: int = 1,
    ) -> tuple[pd.DataFrame, JobRequirements]:
        """Screen all candidates in a directory against a job description."""
        print("=" * 80)
        print("AI-POWERED CANDIDATE SCREENING SYSTEM")
        print("=" * 80)

        print(f"\n[1/3] Extracting job requirements from: {job_description_path}")
        job_req = self.extract_job_requirements(job_description_path)
        print(f"✓ Extracted {len(job_req.core_skills)} core skill groups")
        print(f"  Role: {job_req.title or 'Not specified'}")
        print(f"  Seniority: {job_req.seniority}")
        print("\n  Core Skills:")
        for i, skill_group in enumerate(job_req.core_skills, 1):
            print(f"    {i}. {skill_group.core_skill}")
            if skill_group.additional_skills:
                skills_str = ", ".join(skill_group.additional_skills)
                print(f"       └─ Related: {skills_str}")

        print(f"\n[2/3] Loading resumes from: {resumes_directory}")
        resume_files = find_resumes(resumes_directory)
        print(f"✓ Found {len(resume_files)} resume files")

        print("\n[3/3] Evaluating candidates...")
        total = len(resume_files)

        def run(item):
            i, resume_path = item
            print(f"  [{i}/{total}] Processing: {resume_path.name}")
            return self.evaluate_candidate(resume_path, job_req)

        items = list(enumerate(resume_files, 1))
        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(run, items))
        else:
            results = [run(item) for item in items]

        evaluations = [r for r in results if r]

        df = rank_evaluations(evaluations)

        print("\n✓ Evaluation complete!")
        if df.empty:
            print("  No candidates could be evaluated.")
        else:
            print(f"  Top score: {df['overall_fit_score'].max()}/100")
            print(f"  Average score: {df['overall_fit_score'].mean():.1f}/100")
        print(f"  Candidates evaluated: {len(df)}")

        return df, job_req
