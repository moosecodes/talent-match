"""Load and normalize text from job descriptions and resumes."""

from __future__ import annotations

from pathlib import Path

from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader

# Legacy .doc files are not supported: docx2txt can only read .docx.
RESUME_EXTENSIONS = {".pdf", ".docx"}


def _normalize(docs) -> str:
    # Collapse whitespace within each page, keep page breaks as blank lines
    return "\n\n".join(" ".join(d.page_content.split()) for d in docs)


def load_pdf_text(path: str | Path) -> str:
    return _normalize(PyPDFLoader(str(path)).load())


def load_resume_text(path: str | Path) -> str:
    """Load a PDF or DOCX resume. Raises ValueError for other formats."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        loader = PyPDFLoader(str(path))
    elif suffix == ".docx":
        loader = Docx2txtLoader(str(path))
    else:
        raise ValueError(f"Unsupported file format: {path.suffix}")
    return _normalize(loader.load())


def find_resumes(directory: str | Path) -> list[Path]:
    """Resume files in a directory, sorted by name, skipping hidden files."""
    return sorted(
        (
            f for f in Path(directory).iterdir()
            if f.is_file()
            and f.suffix.lower() in RESUME_EXTENSIONS
            and not f.name.startswith(".")  # Skip hidden files like .DS_Store
        ),
        key=lambda f: f.name.lower(),
    )
