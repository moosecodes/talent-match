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
