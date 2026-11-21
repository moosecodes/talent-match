"""Validate uploaded files and extract their text without keeping them around."""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path, PurePath

from fastapi import UploadFile

from talent_match.core.loaders import load_pdf_text, load_resume_text


class UploadError(ValueError):
    """A problem with an uploaded file, safe to show to the user."""


CHUNK = 64 * 1024


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    data = bytearray()
    while chunk := await upload.read(CHUNK):
        data += chunk
        if len(data) > max_bytes:
            raise UploadError(f"{display_name(upload)} is larger than {max_bytes // (1024 * 1024)} MB.")
    return bytes(data)


def display_name(upload: UploadFile) -> str:
    # Never trust client paths: keep only the final component
    name = PurePath((upload.filename or "file").replace("\\", "/")).name.strip()
    return name[:120] or "file"


TEXT_SUFFIXES = {".txt", ".md"}


def detect_kind(data: bytes, name: str, allow_text: bool = False) -> str:
    suffix = Path(name).suffix.lower()
    if allow_text and suffix in TEXT_SUFFIXES:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise UploadError(f"{name} isn't a UTF-8 text file.") from None
        if b"\x00" in data:
            raise UploadError(f"{name} isn't a text file.")
        return "text"
    if suffix == ".pdf" and data.startswith(b"%PDF-"):
        return "pdf"
    if suffix == ".docx" and data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
    if suffix == ".doc":
        raise UploadError(f"{name}: old .doc files aren't supported. Save it as .docx or PDF.")
    allowed = "PDF, DOCX or TXT" if allow_text else "PDF or DOCX"
    raise UploadError(f"{name} isn't a valid {allowed} file.")


def extract_text(data: bytes, kind: str, name: str) -> str:
    """Write to a private temp file only long enough for the loader to read it."""
    if kind == "text":
        text = data.decode("utf-8")
        if not text.strip():
            raise UploadError(f"{name} is empty.")
        return text
    with tempfile.TemporaryDirectory(prefix="tm-") as tmp:
        path = Path(tmp) / f"upload.{kind}"
        path.write_bytes(data)
        try:
            text = load_pdf_text(path) if kind == "pdf" else load_resume_text(path)
        except Exception as e:  # corrupt or encrypted files
            raise UploadError(f"Couldn't read {name}.") from e
    if not text.strip():
        raise UploadError(f"{name} has no extractable text (is it a scanned image?).")
    return text


def unique_names(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for name in names:
        count = seen.get(name.lower(), 0)
        seen[name.lower()] = count + 1
        if count:
            stem, suffix = Path(name).stem, Path(name).suffix
            name = f"{stem} ({count + 1}){suffix}"
        out.append(name)
    return out
