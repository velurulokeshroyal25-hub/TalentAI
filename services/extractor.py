"""Multi-format resume text extraction (PDF via PyPDF2, DOCX via python-docx, TXT)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from docx import Document
from PyPDF2 import PdfReader


class ExtractionError(ValueError):
    """Raised when an uploaded file cannot be safely validated or extracted."""


def detect_extension(filename: str) -> str:
    """Return normalized lowercase file extension without leading dot."""
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].strip().lower()


def validate_file_magic(file_path: Path, ext: str) -> None:
    """Verify basic file signature / container structure matches declared extension."""
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise ExtractionError("Uploaded file is empty.")

    with file_path.open("rb") as fh:
        header = fh.read(8)

    if ext == "pdf":
        if not header.startswith(b"%PDF-"):
            raise ExtractionError("Invalid PDF file signature.")
    elif ext == "docx":
        if not zipfile.is_zipfile(file_path):
            raise ExtractionError("Invalid DOCX file: not a valid OpenXML archive.")
        with zipfile.ZipFile(file_path, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                raise ExtractionError("Invalid DOCX file: missing word/document.xml.")
    elif ext == "txt":
        if b"\x00" in header:
            raise ExtractionError("Invalid plain-text file: binary content detected.")
    else:
        raise ExtractionError(f"Unsupported file format: .{ext or 'unknown'}")


def _extract_pdf(file_path: Path) -> str:
    try:
        reader = PdfReader(str(file_path))
        if reader.is_encrypted:
            raise ExtractionError("Encrypted PDF files are not supported.")
        pages: list[str] = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text)
        return "\n".join(pages).strip()
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"Failed to parse PDF document: {exc}") from exc


def _extract_docx(file_path: Path) -> str:
    try:
        doc = Document(str(file_path))
        chunks: list[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                chunks.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    chunks.append(row_text)
        return "\n".join(chunks).strip()
    except Exception as exc:
        raise ExtractionError(f"Failed to parse DOCX document: {exc}") from exc


def _extract_txt(file_path: Path) -> str:
    raw = file_path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    raise ExtractionError("Unable to decode text file encoding.")


def extract_text(file_path: str | Path, file_type: str | None = None) -> tuple[str, str]:
    """Validate and extract plain text from a PDF, DOCX, or TXT resume.

    Returns:
        (normalized_text, file_type)
    """
    path = Path(file_path)
    ext = (file_type or detect_extension(path.name)).lower().lstrip(".")
    validate_file_magic(path, ext)

    if ext == "pdf":
        text = _extract_pdf(path)
    elif ext == "docx":
        text = _extract_docx(path)
    elif ext == "txt":
        text = _extract_txt(path)
    else:
        raise ExtractionError(f"Unsupported file format: .{ext}")

    # Normalize line endings and strip stray null bytes
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) < 20:
        raise ExtractionError("No readable resume text could be extracted from the file.")
    return text, ext
