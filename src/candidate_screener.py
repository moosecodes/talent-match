"""
AI-Powered Candidate Screening System
A production-grade application for automated resume screening and candidate evaluation.

Author: Moosecodes<moosecodes@gmail.com>
"""

import os
import zipfile
from pathlib import Path
from typing import List, Optional, Type, TypeVar, Literal
import pandas as pd
from dotenv import load_dotenv

from pydantic import BaseModel, Field, conint, constr
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI
from langchain_community.document_loaders import Docx2txtLoader
from langchain_community.document_loaders import PyPDFLoader

# Load environment variables
load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()  # openai | hf
HF_TOKEN = os.getenv("HF_TOKEN")

if LLM_PROVIDER == "openai":
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Missing OPENAI_API_KEY")
    os.environ.pop("OPENAI_BASE_URL", None)  # keep for OpenAI only
elif LLM_PROVIDER == "hf":
    if not HF_TOKEN:
        raise ValueError("Missing HF_TOKEN")
    # Hugging Face Inference Providers OpenAI-compatible router
    os.environ["OPENAI_API_KEY"] = HF_TOKEN
    os.environ["OPENAI_BASE_URL"] = "https://router.huggingface.co/v1"
else:
    raise ValueError(f"Invalid LLM_PROVIDER: {LLM_PROVIDER}")

# Type variable for generic schema handling
T = TypeVar("T", bound=BaseModel)

# ============================================================================
# PYDANTIC SCHEMAS - Define structured output models
# ============================================================================

class SkillGroup(BaseModel):
    """Represents a core skill with associated supplementary skills."""
    core_skill: constr(strip_whitespace=True, min_length=1) = Field(
        ...,
        description="Primary required skill"
    )
    additional_skills: List[constr(strip_whitespace=True, min_length=1)] = Field(
        default_factory=list,
        description="Supplementary skills/tools strongly associated with the core skill",
    )


class JobRequirements(BaseModel):
    """Structured representation of job requirements extracted from job description."""
    title: Optional[str] = Field(None, description="Role title if inferable")
    seniority: Optional[Literal["Intern", "Junior", "Mid", "Senior", "Staff", "Principal", "Unknown"]] = "Unknown"
    core_skills: List[SkillGroup] = Field(..., min_length=1)
    nice_to_have: List[str] = Field(default_factory=list)
    must_have_constraints: List[str] = Field(default_factory=list)


class CandidateEvaluation(BaseModel):
    """Structured evaluation of a candidate against job requirements."""
    candidate_name: Optional[str] = None
    overall_fit_score: conint(ge=0, le=100) = Field(
        ...,
        description="Overall fit score 0-100"
    )
    strong_matches: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    red_flags: List[str] = Field(default_factory=list)
    rationale: str = Field(..., description="Concise justification")
    recommendation: Literal["Strong Yes", "Yes", "Maybe", "No"] = Field(...)


# ============================================================================
# SYSTEM PROMPTS - Define AI behavior
# ============================================================================

JOB_SYSTEM_PROMPT = (
    "You extract job requirements from job descriptions. "
    "Be strict and evidence-based. "
    "Prefer fewer, higher-confidence items over speculation. "
    "Do not hallucinate requirements."
)

CANDIDATE_SYSTEM_PROMPT = (
    "You evaluate a candidate against job requirements. "
    "Score consistently. "
    "Only claim matches supported by the resume text. "
    "If uncertain, treat as a gap/unknown."
)


# ============================================================================
# CORE FUNCTIONS
# ============================================================================
class CandidateScreener:
    """Main application class for AI-powered candidate screening."""
    model = os.getenv("HF_MODEL") if LLM_PROVIDER == "hf" else os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    def __init__(self, model: str = model, temperature: float = 0):
        """Initialize the screener with LLM configuration."""
        self.llm = ChatOpenAI(model=model, temperature=temperature)

    def call_structured(
        self,
        schema: Type[T],
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 2,
    ) -> T:
        """
        Force schema-compliant output via LangChain structured outputs.

        Args:
            schema: Pydantic model class for structured output
            system_prompt: System instructions for the LLM
            user_prompt: User query/content
            max_retries: Number of retry attempts on validation failure

        Returns:
            Validated instance of the schema

        Raises:
            RuntimeError: If all retry attempts fail
        """
        structured_llm = self.llm.with_structured_output(schema)
        last_err: Exception | None = None
        prompt_for_retry = user_prompt

        for attempt in range(max_retries + 1):
            try:
                return structured_llm.invoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=prompt_for_retry),
                ])
            except Exception as e:
                last_err = e
                prompt_for_retry = (
                    user_prompt
                    + "\n\nIMPORTANT: Your previous output failed schema validation. "
                    "Return ONLY valid JSON that matches the schema exactly. "
                    "No markdown fences. No extra keys."
                )

        raise RuntimeError(
            f"Structured output failed after {max_retries + 1} attempts: {last_err}"
        ) from last_err

    def extract_job_requirements(self, job_description_path: str) -> JobRequirements:
        """
        Extract structured job requirements from a PDF job description.

        Args:
            job_description_path: Path to the job description PDF

        Returns:
            JobRequirements object with extracted skills and constraints
        """
        # Load and normalize job description
        pdf_loader = PyPDFLoader(job_description_path)
        job_docs = pdf_loader.load()
        job_text = "\n\n".join(
            " ".join(doc.page_content.split()) for doc in job_docs
        )

        # Create extraction prompt
        skill_extraction_prompt = f"""
Job Description:
{job_text}

Return a JobRequirements object.

Rules:
- Extract only essential, non-optional skills required for the role.
- Normalize skill names (industry-standard wording). Deduplicate aggressively.
- For each core skill, include tightly-related additional skills/tools when relevant.
- If there are hard constraints (e.g., clearance, location, degree, years, work auth),
  include them in must_have_constraints.
- No prose. No markdown fences. Output must validate against the schema.
"""

        # Extract with schema validation
        return self.call_structured(
            schema=JobRequirements,
            system_prompt=JOB_SYSTEM_PROMPT,
            user_prompt=skill_extraction_prompt,
        )

    def load_resume(self, resume_path: Path) -> str:
        """
        Load and normalize text from a resume file (PDF or DOCX).

        Args:
            resume_path: Path to the resume file

        Returns:
            Normalized resume text

        Raises:
            ValueError: If file format is unsupported
        """
        file_str = str(resume_path)

        if file_str.lower().endswith(".pdf"):
            loader = PyPDFLoader(file_str)
        elif file_str.lower().endswith((".docx", ".doc")):
            loader = Docx2txtLoader(file_str)
        else:
            raise ValueError(f"Unsupported file format: {resume_path.suffix}")

        docs = loader.load()
        return "\n\n".join(" ".join(d.page_content.split()) for d in docs)

    def evaluate_candidate(
        self,
        resume_path: Path,
        job_requirements: JobRequirements
    ) -> dict:
        """
        Evaluate a single candidate against job requirements.

        Args:
            resume_path: Path to candidate's resume
            job_requirements: Extracted job requirements

        Returns:
            Dictionary with evaluation results
        """
        try:
            resume_text = self.load_resume(resume_path)
        except Exception as e:
            print(f"Error loading {resume_path.name}: {e}")
            return None

        # Create evaluation prompt
        evaluation_prompt = f"""
Job Requirements (JSON):
{job_requirements.model_dump_json(indent=2)}

Candidate Resume:
{resume_text}

Return a CandidateEvaluation object.

Scoring guidance:
- 90-100: meets core requirements strongly with clear evidence
- 70-89: meets most core requirements with minor gaps
- 50-69: partial match with significant gaps
- <50: poor match

Rules:
- Only claim matches supported by the resume text.
- If uncertain, list as a gap or unknown.
- rationale: 2-5 sentences, concise.
"""

        # Evaluate with schema validation
        evaluation = self.call_structured(
            schema=CandidateEvaluation,
            system_prompt=CANDIDATE_SYSTEM_PROMPT,
            user_prompt=evaluation_prompt,
        )

        return {
            "resume_file": resume_path.name,
            "candidate_name": evaluation.candidate_name,
            "overall_fit_score": evaluation.overall_fit_score,
            "recommendation": evaluation.recommendation,
            "strong_matches": ", ".join(evaluation.strong_matches),
            "gaps": ", ".join(evaluation.gaps),
            "red_flags": ", ".join(evaluation.red_flags),
            "rationale": evaluation.rationale,
        }

    def screen_candidates(
        self,
        job_description_path: str,
        resumes_directory: str,
    ) -> tuple[pd.DataFrame, "JobRequirements"]:
        """
        Screen all candidates in a directory against a job description.

        Args:
            job_description_path: Path to job description PDF
            resumes_directory: Directory containing candidate resumes

        Returns:
            DataFrame with ranked candidate evaluations
        """
        print("=" * 80)
        print("AI-POWERED CANDIDATE SCREENING SYSTEM")
        print("=" * 80)

        # Extract job requirements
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

        # Load resume files
        print(f"\n[2/3] Loading resumes from: {resumes_directory}")
        resume_dir = Path(resumes_directory)

        # Filter for valid resume files only
        VALID_EXTENSIONS = {'.pdf', '.docx', '.doc'}
        resume_files = [
            f for f in resume_dir.iterdir()
            if f.is_file()
            and f.suffix.lower() in VALID_EXTENSIONS
            and not f.name.startswith('.')  # Skip hidden files like .DS_Store
        ]
        print(f"✓ Found {len(resume_files)} resume files")

        # Evaluate each candidate
        print("\n[3/3] Evaluating candidates...")
        evaluations = []
        for i, resume_path in enumerate(resume_files, 1):
            print(f"  [{i}/{len(resume_files)}] Processing: {resume_path.name}")
            result = self.evaluate_candidate(resume_path, job_req)
            if result:
                evaluations.append(result)

        # Create and sort results
        df = pd.DataFrame(evaluations).sort_values(
            "overall_fit_score",
            ascending=False
        ).reset_index(drop=True)

        print(f"\n✓ Evaluation complete!")
        print(f"  Top score: {df['overall_fit_score'].max()}/100")
        print(f"  Average score: {df['overall_fit_score'].mean():.1f}/100")
        print(f"  Candidates evaluated: {len(df)}")

        return df, job_req


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def generate_selection_summary(df: pd.DataFrame) -> str:
    """Generate a markdown summary of top candidates."""
    if len(df) == 0:
        return "No candidates evaluated."

    top = df.head(1).to_dict(orient="records")[0]
    runner_ups = df.iloc[1:3].to_dict(orient="records") if len(df) >= 3 else df.iloc[1:].to_dict(orient="records")

    def _format_candidate(row, label):
        name = row.get("candidate_name") or "Unknown"
        return f"""### {label}: {name} ({row.get('resume_file')})
- **Fit score:** {row.get('overall_fit_score')} / 100
- **Recommendation:** {row.get('recommendation')}
- **Strong matches:** {row.get('strong_matches') or '—'}
- **Gaps:** {row.get('gaps') or '—'}
- **Red flags:** {row.get('red_flags') or '—'}
- **Rationale:** {row.get('rationale') or '—'}
"""

    summary = _format_candidate(top, "Top Pick")
    for i, runner_up in enumerate(runner_ups, start=1):
        summary += "\n" + _format_candidate(runner_up, f"Runner-up #{i}")

    return summary


def export_results(df: pd.DataFrame, output_path: str = "candidate_rankings.csv"):
    """Export results to CSV."""
    df.to_csv(output_path, index=False)
    print(f"\n✓ Results exported to: {output_path}")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Main execution function."""
    # Configuration
    source_dir = Path(__file__).parent
    root_dir = source_dir.parent

    JOB_DESCRIPTION = str(source_dir / "job_descriptions" / "Job_Description_Artificial Intelligence Engineer.pdf")
    # JOB_DESCRIPTION = str(source_dir / "job_descriptions" / "Job_Description_Senior_Lead AI Developer.pdf")

    RESUMES_ZIP = str(root_dir / "candidates" / "Candidate_Resumes.zip")
    RESUMES_DIR = str(root_dir / "Candidate_Resumes")

    # Extract resumes if needed
    if not Path(RESUMES_DIR).exists():
        print("Extracting resumes from ZIP...")
        with zipfile.ZipFile(RESUMES_ZIP, 'r') as zip_ref:
            zip_ref.extractall(root_dir)

    # Initialize screener
    screener = CandidateScreener(model="gpt-4o-mini", temperature=0)

    # Run screening
    screening_results, job_req = screener.screen_candidates(
        job_description_path=JOB_DESCRIPTION,
        resumes_directory=RESUMES_DIR,
    )

    # Generate summary
    print("\n" + "=" * 80)
    print("TOP CANDIDATES")
    print("=" * 80)
    summary = generate_selection_summary(screening_results)
    print(summary)

    # Export results
    export_results(screening_results)

    return screening_results, job_req


if __name__ == "__main__":
    results_df, job_requirements = main()
