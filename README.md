# Talent Match — LLM-Powered Resume Screening

Talent Match is an AI-assisted candidate screening pipeline. It ingests a job description (PDF) and a batch of resumes (PDF), extracts role requirements, summarizes candidates, and selects best-fit candidates with reasoning.

This project is designed as an Applied GenAI portfolio piece (LLM + document ingestion + deterministic prompts + structured outputs) aligned with my Johns Hopkins University Applied Generative AI certification.

## What it does
- Loads a job description PDF
- Extracts a role-accurate skills map (core + supplementary skills)
- Unzips and loads a batch of candidate resumes
- Produces:
  - Candidate summaries (executive format)
  - Best-fit selection + runner-ups with reasoning

## Tech
- Python 3.11
- LangChain + OpenAI (ChatOpenAI)
- PDF ingestion: PyPDFLoader / pypdf
- Pandas (next step: scoring + export)
- (Planned) ChromaDB / RAG for scalable screening

## Repo structure
- `environment.yml` — conda env
- `src/job_descriptions/` — sample job description PDFs
- `src/candidates/Candidate_Resumes.zip` — sample resume batch
- `src/notebooks/Gemeni_Candidate_Screener.ipynb` — main demo notebook

## Quickstart
### 1) Create environment
```bash
conda env create -f environment.yml
conda activate talent-match
