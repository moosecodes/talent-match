# Talent Match – AI-Powered Resume Screening

Talent Match is an AI-powered candidate screening system that automates resume evaluation against job requirements. It uses large language models with structured outputs to extract skills from job descriptions, evaluate candidates, and rank them by fit score with detailed reasoning.

This project is designed as an Applied GenAI portfolio piece demonstrating LLM orchestration, document processing, schema-driven outputs, and production-grade Python development. Built as part of the Johns Hopkins University Applied Generative AI certification.

---

## 🎯 What It Does

1. **Extracts structured requirements** from job description PDFs
   - Core skills with related technologies
   - Nice-to-have qualifications
   - Hard constraints (clearance, location, etc.)

2. **Evaluates candidates** against requirements
   - Loads PDF and DOCX resumes
   - Generates fit scores (0-100)
   - Identifies strong matches and gaps
   - Flags potential concerns

3. **Ranks and reports** results
   - Sorted CSV export with all candidates
   - Console summary of top 3 picks
   - Detailed rationale for each evaluation

---

## 🛠️ Tech Stack

- **Python 3.11**
- **LangChain** – LLM orchestration and document loading
- **OpenAI GPT-4o-mini** – Structured output generation
- **Pydantic** – Schema validation and type safety
- **Pandas** – Data manipulation and export
- **PyPDF** – PDF document parsing
- **python-docx** – DOCX document parsing

---

## 📁 Project Structure

```
.
├── README.md
├── environment.yml              # Conda environment specification
├── docs/
│   └── architecture.md          # System architecture diagram
├── src/
│   ├── candidate_screener.py   # Main application code
│   └── job_descriptions/        # Sample job description PDFs
└── candidates/
    └── Candidate_Resumes.zip    # Sample resume batch
```

For detailed usage examples and advanced configurations, see [EXAMPLES.md](docs/EXAMPLES.md).

---

# Architecture

```mermaid
flowchart TD
    A[Job Description PDF] --> B[PyPDFLoader]
    B --> C[Text Normalization]
    C --> D[LLM + Structured Output<br/>JobRequirements Schema]

    E[Resume Directory] --> F[Batch File Discovery<br/>PDF/DOCX]
    F --> G[Document Loaders<br/>PyPDF/Docx2txt]
    G --> H[Text Normalization]

    D --> I[Job Requirements<br/>Core Skills + Constraints]
    H --> J[Resume Text]

    I --> K[LLM + Structured Output<br/>CandidateEvaluation Schema]
    J --> K

    K --> L[Evaluation Results<br/>Score + Matches + Gaps]
    L --> M[Pandas DataFrame<br/>Sorted by Fit Score]
    M --> N[CSV Export<br/>candidate_rankings.csv]
    M --> O[Console Summary<br/>Top 3 Candidates]

    style D fill:#e1f5ff
    style K fill:#e1f5ff
    style I fill:#fff4e1
    style L fill:#fff4e1
    style N fill:#e8f5e9
    style O fill:#e8f5e9
```

---

## 🚀 Quickstart

### 1. Create Environment

Using Conda:
```bash
conda env create -f environment.yml
conda activate talent-match
```

Using pip:
```bash
pip install langchain langchain-openai langchain-community pydantic pandas python-dotenv pypdf docx2txt
```

### 2. Configure API Key

Create a `.env` file in the project root:
```bash
OPENAI_API_KEY=your_api_key_here
```

Or export directly:
```bash
export OPENAI_API_KEY=your_api_key_here
```

### 3. Run the Screener

```bash
cd src
python candidate_screener.py
```

The script will:
- Extract requirements from the job description
- Process all resumes in the candidates directory
- Generate rankings and export to CSV

### 4. View Results

**Console Output:**
```
================================================================================
AI-POWERED CANDIDATE SCREENING SYSTEM
================================================================================

[1/3] Extracting job requirements from: job_descriptions/Job_Description_AI_Engineer.pdf
✓ Extracted 5 core skill groups
  Role: Artificial Intelligence Engineer
  Seniority: Senior

[2/3] Loading resumes from: ../Candidate_Resumes
✓ Found 15 resume files

[3/3] Evaluating candidates...
  [1/15] Processing: john_doe_resume.pdf
  [2/15] Processing: jane_smith_resume.pdf
  ...

✓ Evaluation complete!
  Top score: 87/100
  Average score: 64.3/100
  Candidates evaluated: 15

================================================================================
TOP CANDIDATES
================================================================================

### Top Pick: Jane Smith (jane_smith_resume.pdf)
- **Fit score:** 87 / 100
- **Recommendation:** Strong Yes
- **Strong matches:** Machine Learning, Python, TensorFlow, Cloud Deployment
- **Gaps:** Limited NLP experience
- **Red flags:** —
- **Rationale:** Strong ML engineering background with 5+ years experience.
  Demonstrated proficiency in model deployment and cloud infrastructure.
  All core technical requirements met with concrete project examples.

### Runner-up #1: Michael Chen (michael_chen_resume.pdf)
- **Fit score:** 82 / 100
...
```

**CSV Export:** `candidate_rankings.csv`
```csv
resume_file,candidate_name,overall_fit_score,recommendation,strong_matches,gaps,red_flags,rationale
jane_smith_resume.pdf,Jane Smith,87,Strong Yes,"Machine Learning, Python, TensorFlow","Limited NLP experience",—,"Strong ML engineering background..."
```

### Visual Examples

**Terminal Output**
![Terminal Output](docs/images/terminal_output.png)
*The system provides real-time progress updates and summary statistics*

![Terminal Output](docs/images/terminal_output_2.png)
*The system provides real-time progress updates and summary statistics*

**CSV Results**
![CSV Output](docs/images/csv_output.png)
*Exported rankings include detailed evaluation metrics for each candidate*

---

## 🔧 Configuration

### Change Job Description

Edit the `JOB_DESCRIPTION` path in `candidate_screener.py`:
```python
JOB_DESCRIPTION = str(source_dir / "job_descriptions" / "your_job_description.pdf")
```

### Change LLM Model

Modify the model parameter:
```python
screener = CandidateScreener(model="gpt-4o", temperature=0)
```

Supported models:
- `gpt-4o-mini` (default, cost-effective)
- `gpt-4o` (more accurate, higher cost)
- `gpt-4-turbo`

### Adjust Scoring Criteria

Modify the scoring guidance in the `evaluate_candidate` method's prompt:
```python
Scoring guidance:
- 90-100: meets core requirements strongly with clear evidence
- 70-89: meets most core requirements with minor gaps
- 50-69: partial match with significant gaps
- <50: poor match
```

---

## 📊 Sample Output

### Job Requirements Extraction
```python
JobRequirements(
    title="Artificial Intelligence Engineer",
    seniority="Senior",
    core_skills=[
        SkillGroup(
            core_skill="Machine Learning",
            additional_skills=["TensorFlow", "PyTorch", "scikit-learn"]
        ),
        SkillGroup(
            core_skill="Python Programming",
            additional_skills=["NumPy", "Pandas", "REST APIs"]
        ),
        ...
    ],
    must_have_constraints=["US Work Authorization", "5+ years experience"]
)
```

### Candidate Evaluation
```python
CandidateEvaluation(
    candidate_name="Jane Smith",
    overall_fit_score=87,
    strong_matches=["Machine Learning", "Python", "TensorFlow", "Cloud Deployment"],
    gaps=["Limited NLP experience"],
    red_flags=[],
    rationale="Strong ML engineering background with 5+ years experience...",
    recommendation="Strong Yes"
)
```

---

## 🏗️ Architecture

The system uses a three-stage pipeline:

1. **Requirements Extraction** – LLM extracts structured skills and constraints from job descriptions
2. **Candidate Evaluation** – Each resume is evaluated against requirements with schema-validated outputs
3. **Ranking & Export** – Results are aggregated, sorted by fit score, and exported

See [docs/architecture.md](docs/architecture.md) for detailed flow diagram.

### Key Design Decisions

**Structured Outputs**: Uses Pydantic schemas with LangChain's `with_structured_output()` to ensure valid, parseable responses every time.

**Retry Logic**: Failed schema validations trigger automatic retries with enhanced prompts.

**Text Normalization**: Removes extra whitespace and formatting inconsistencies before LLM processing.

**Deterministic Scoring**: Zero temperature setting for consistent evaluations across runs.

---

## ⚠️ Limitations

- **Sequential Processing**: Evaluates candidates one-by-one (no batch parallelization)
- **API Costs**: Each resume requires 1-2 LLM calls (~$0.01-0.05 per candidate with gpt-4o-mini)
- **Language Support**: English-language resumes only
- **Score Variability**: LLM-generated scores may have slight variations despite low temperature
- **File Size**: Large PDFs (>50 pages) may hit token limits
- **No Caching**: Re-runs reprocess all documents (no incremental updates)

---

## 🔮 Future Enhancements

- [ ] **Parallel Processing**: Use `asyncio` or `concurrent.futures` for batch evaluations
- [ ] **Vector Search**: Add ChromaDB/Pinecone for semantic candidate matching
- [ ] **CLI Interface**: Add argparse for custom job descriptions and output paths
- [ ] **Unit Tests**: Test suite for core functions and schema validation
- [ ] **Cost Tracking**: Monitor and report OpenAI API costs per screening run
- [ ] **Resume Parsing**: Extract structured data (education, work history) before evaluation
- [ ] **Bias Detection**: Flag potentially discriminatory evaluation criteria
- [ ] **Multi-language**: Support for non-English resumes
- [ ] **Web Interface**: Gradio/Streamlit UI for non-technical users
- [ ] **Explainability**: Highlight specific resume sections that support/contradict requirements

---

## 🧪 Testing Locally

### Using Provided Sample Data

The repository includes sample data:
- Job description: `src/job_descriptions/Job_Description_Artificial Intelligence Engineer.pdf`
- Resumes: `candidates/Candidate_Resumes.zip` (15 anonymized resumes)

Simply run the script as-is to see results with sample data.

### Using Your Own Data

1. Add your job description PDF to `src/job_descriptions/`
2. Place resumes (PDF or DOCX) in a directory
3. Update paths in `candidate_screener.py`:
   ```python
   JOB_DESCRIPTION = "path/to/your/job_description.pdf"
   RESUMES_DIR = "path/to/your/resumes"
   ```

---

## 📄 License

MIT License - feel free to use this code for your own projects.

---

## 🤝 Contributing

This is a portfolio project, but suggestions are welcome! See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines.

Feel free to:
- Open issues for bugs or enhancement ideas
- Submit PRs for improvements
- Share your own use cases

---

## 👤 Author

**Moosecodes**