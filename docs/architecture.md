```md
# Architecture

```mermaid

flowchart TD
  A[Job Description PDF] --> B[PDF Loader + Normalize]
  B --> C[LLM: Skills Map Extraction]

  D[Resumes ZIP] --> E[Unzip Batch]
  E --> F[PDF Loader + Normalize]
  F --> G[LLM: Candidate Summaries]

  C --> H[LLM: Fit Reasoning + Selection]
  G --> H

  H --> I[Outputs: Best Fit + Runner-ups + Reasoning]
