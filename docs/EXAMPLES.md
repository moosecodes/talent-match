# Usage Examples

This document provides practical examples for common use cases with Talent Match.

> These examples use the command line and Python API. The web app at
> talent.moosecodes.net runs the same code; see the [README](../README.md).
> Prompts and scoring live in `talent_match/core/prompts.py`. The test suite checks
> them against the original v0.0.1 assignment, so if you change them on purpose,
> re-capture the fixtures with `python scripts/capture_v001_fixtures.py` from a
> branch where you also update that script's expectations.

---

## Table of Contents

1. [Basic Usage](#basic-usage)
2. [Screening for Different Seniority Levels](#screening-for-different-seniority-levels)
3. [Customizing Scoring Criteria](#customizing-scoring-criteria)
4. [Adding Custom Constraints](#adding-custom-constraints)
5. [Batch Processing Multiple Job Descriptions](#batch-processing-multiple-job-descriptions)
6. [Handling Edge Cases](#handling-edge-cases)

---

## Basic Usage

### Standard Screening Run

```bash
# 1. Activate environment
conda activate talent-match

# 2. Set API key (if not in .env)
export OPENAI_API_KEY=your_key_here

# 3. Run the screener (the original assignment command still works)
cd src
python candidate_screener.py

# ...or with options, from the repo root
python -m talent_match --job "src/job_descriptions/Job_Description_AI_ML Engineer.pdf" \
    --resumes Candidate_Resumes --output rankings.csv --workers 4
```

**Expected Output:**
- Job requirements extraction
- Progress for each candidate (1/37, 2/37, etc.)
- Top 3 candidates summary
- CSV export: `candidate_rankings.csv`

---

## Screening for Different Seniority Levels

### Example 1: Screening for Junior Roles

Edit `talent_match/core/prompts.py` to adjust the scoring prompt for junior-level expectations:

```python
evaluation_prompt = f"""
Job Requirements (JSON):
{job_requirements.model_dump_json(indent=2)}

Candidate Resume:
{resume_text}

Return a CandidateEvaluation object.

Scoring guidance (Junior Level):
- 90-100: strong fundamentals with relevant coursework/internships
- 70-89: meets basic requirements with some practical experience
- 50-69: shows potential but lacks direct experience
- <50: insufficient background for junior role

Rules:
- Value learning potential and foundational skills
- Consider academic projects and bootcamp experience
- Only claim matches supported by the resume text.
"""
```

### Example 2: Screening for Senior/Staff Roles

For senior roles, emphasize leadership and scale:

```python
Scoring guidance (Senior/Staff Level):
- 90-100: extensive experience (7+ years) with clear technical leadership
- 70-89: strong technical depth with some leadership experience
- 50-69: solid IC experience but limited scope/leadership
- <50: insufficient seniority or specialization

Additional criteria:
- System design experience at scale
- Team leadership or mentorship
- Architecture decision-making
- Production incident handling
```

---

## Customizing Scoring Criteria

### Example 3: Industry-Specific Scoring

For healthcare/medical AI roles:

```python
# Add to the evaluation prompt
Additional evaluation criteria:
- HIPAA compliance awareness
- Medical imaging experience (DICOM, NIfTI)
- Clinical collaboration experience
- Regulatory knowledge (FDA, CE Mark)
- Publications in medical AI

Weight these domain-specific skills at 30% of total score.
```

### Example 4: Emphasizing Specific Technologies

```python
# Modify the job requirements extraction
skill_extraction_prompt = f"""
Job Description:
{job_text}

CRITICAL: For this role, prioritize the following technologies:
- PyTorch (required, not optional)
- Medical imaging (highly weighted)
- Azure cloud (must-have)

Return a JobRequirements object with these priorities reflected.
"""
```

---

## Adding Custom Constraints

### Example 5: Geographic Requirements

Add to the `JobRequirements` schema:

```python
class JobRequirements(BaseModel):
    # ... existing fields ...
    location_requirements: List[str] = Field(
        default_factory=list,
        description="Geographic or timezone constraints"
    )
```

Then update the extraction prompt:

```python
- If there are location constraints (e.g., "NYC-based", "US timezone",
  "Remote US-only"), include them in location_requirements.
```

### Example 6: Clearance/Authorization

```python
# Add to evaluation prompt
Red flag criteria:
- If job requires US work authorization and resume shows visa sponsorship needs
- If job requires security clearance and resume shows non-US citizenship
- If job is on-site and resume indicates remote-only preference
```

---

## Batch Processing Multiple Job Descriptions

### Example 7: Processing Multiple Roles

Create a batch processing script `batch_screen.py`:

```python
from pathlib import Path
from talent_match.core import CandidateScreener, export_results

def batch_process_jobs():
    screener = CandidateScreener()  # model from OPENAI_MODEL / HF_MODEL

    job_descriptions = [
        "src/job_descriptions/Job_Description_Artificial Intelligence Engineer.pdf",
        "src/job_descriptions/Job_Description_AI_ML Engineer.pdf",
        "src/job_descriptions/Job_Desription_Senior_Lead AI Developer.pdf"
    ]

    for job_path in job_descriptions:
        print(f"\n{'='*80}")
        print(f"Processing: {Path(job_path).stem}")
        print(f"{'='*80}")

        results_df, job_req = screener.screen_candidates(
            job_description_path=job_path,
            resumes_directory="Candidate_Resumes",
            workers=4,
        )

        # Export with job-specific filename
        output_name = f"rankings_{Path(job_path).stem}.csv"
        export_results(results_df, output_name)

if __name__ == "__main__":
    batch_process_jobs()
```

---

## Handling Edge Cases

### Example 8: Dealing with Parse Failures

Built in since v1.0: a resume that can't be read, or whose evaluation fails
schema validation three times, is skipped with an `Error loading ...` /
`Error evaluating ...` message and the rest of the run continues. If you'd
rather keep a placeholder row in the CSV, override `evaluate_candidate`:

```python
def evaluate_candidate_with_fallback(
    self,
    resume_path: Path,
    job_requirements: JobRequirements
) -> dict:
    """Enhanced version with fallback handling."""

    try:
        resume_text = self.load_resume(resume_path)
    except Exception as e:
        print(f"❌ Error loading {resume_path.name}: {e}")
        # Return placeholder result instead of None
        return {
            "resume_file": resume_path.name,
            "candidate_name": "PARSE_ERROR",
            "overall_fit_score": 0,
            "recommendation": "No",
            "strong_matches": "",
            "gaps": "Unable to parse resume",
            "red_flags": f"File parsing error: {str(e)}",
            "rationale": "Resume file could not be processed",
        }

    # ... rest of evaluation logic
```

### Example 9: Filtering Out Low-Quality Candidates

```python
# After screening, filter before export
screening_results = screening_results[
    screening_results['overall_fit_score'] >= 50
]

print(f"\n📊 Filtered to {len(screening_results)} candidates with score ≥ 50")
```

### Example 10: Handling Very Large Resume Batches

The OpenAI client already retries rate-limit errors with backoff. To go faster,
pass `--workers 4` (CLI) or `workers=4` (`screen_candidates`). To go slower,
add a delay:

```python
import time

def screen_candidates_with_rate_limiting(
    self,
    job_description_path: str,
    resumes_directory: str,
    delay_seconds: float = 1.0
):
    """Add rate limiting for large batches."""

    # ... existing code ...

    for i, resume_path in enumerate(resume_files, 1):
        print(f"  [{i}/{len(resume_files)}] Processing: {resume_path.name}")
        result = self.evaluate_candidate(resume_path, job_req)
        if result:
            evaluations.append(result)

        # Rate limiting
        if i < len(resume_files):
            time.sleep(delay_seconds)

    # ... rest of code
```

---

## Cost Estimation

### Estimating API Costs

With `gpt-4o-mini`:
- Job requirements extraction: ~$0.01 per job description
- Candidate evaluation: ~$0.02 per resume
- **Total for 37 candidates**: ~$0.75

With `gpt-4o`:
- Job requirements extraction: ~$0.05 per job description
- Candidate evaluation: ~$0.10 per resume
- **Total for 37 candidates**: ~$3.75

---

## Tips & Best Practices

1. **Start with a small batch** - Test with 5-10 resumes before processing all 37
2. **Review requirements first** - Check the extracted job requirements before evaluating candidates
3. **Adjust temperature** - Keep at 0 for consistency, increase to 0.1-0.3 for more creative evaluations
4. **Model selection** - Use `gpt-4o-mini` for cost-effective screening, `gpt-4o` for critical hires
5. **Validate results** - Spot-check the top 5 candidates manually to verify scoring accuracy
6. **Iterate on prompts** - If scores seem consistently too high or low, adjust scoring guidance

---

## Troubleshooting

### Issue: All scores are too high/low

**Solution**: Adjust the scoring guidance in `evaluate_candidate()` to be more/less strict.

### Issue: Missing key skills in extraction

**Solution**: Add explicit instructions in `extract_job_requirements()` prompt to look for specific skill categories.

### Issue: Inconsistent recommendations

**Solution**: Lower temperature to 0 and add more specific rules about when to use each recommendation tier.

### Issue: API rate limits

**Solution**: Add sleep delays between candidates (see Example 10).

---

## Advanced: Custom Evaluation Criteria

You can add your own schema and call it with `screener.call_structured(...)`,
for example to pull out years of experience per skill or certifications.

Don't ask the model to infer protected characteristics (race, gender, age,
disability, religion, national origin and so on), or proxies for them, from
resumes. Using them in hiring decisions is illegal in many jurisdictions,
including under US Title VII, and model guesses about them are unreliable.
