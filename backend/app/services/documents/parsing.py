"""PDF text extraction and page-aware chunking.

Pure-ish functions: `extract_pages` does file I/O (it has to — it reads a
PDF), but has no side effects beyond that single read, and `chunk_text` /
`chunk_pages` are pure. Every chunk always carries the page number it came
from, because citations in the Company Intelligence module (Phase 4) are
only trustworthy if they point at a real page — never a span estimated or
guessed after the fact.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class PageText:
    """Raw extracted text for one page of a PDF (1-indexed, matching how a
    human would cite it: 'see page 3', not 'see page 2' for the third page)."""

    page_number: int
    text: str


@dataclass(frozen=True)
class Chunk:
    """One chunk of a document, always traceable to a single page."""

    page_number: int
    chunk_index: int
    content: str


class PdfParseError(RuntimeError):
    """Raised when a PDF can't be opened or read. Never silently returns an
    empty document — a failed parse must be visible, not mistaken for an
    empty one."""


def sha256_of_file(path: str | Path) -> str:
    """Hash the file's bytes — used to detect duplicate uploads (the
    `documents.sha256 unique` constraint) and to let a caller verify a file
    wasn't altered between read and store."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pages(path: str | Path) -> list[PageText]:
    """Extract text from every page of a PDF, 1-indexed.

    Raises PdfParseError if the file can't be opened or has zero pages —
    never returns an empty list silently, since an empty list is
    indistinguishable from "this PDF has no pages", which should never
    actually happen for a valid upload.
    """
    path = Path(path)
    if not path.exists():
        raise PdfParseError(f"File not found: {path}")
    try:
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) == 0:
                raise PdfParseError(f"PDF has zero pages: {path}")
            return [PageText(page_number=i + 1, text=(page.extract_text() or "")) for i, page in enumerate(pdf.pages)]
    except PdfParseError:
        raise
    except Exception as e:  # pdfplumber/pypdfium2 can raise several exception types for a corrupt file
        raise PdfParseError(f"Could not parse PDF {path}: {e}") from e


def chunk_text(text: str, page_number: int, chunk_chars: int = 1500, overlap_chars: int = 200, start_index: int = 0) -> list[Chunk]:
    """Split one page's text into overlapping chunks, each tagged with the
    page number it came from and a 0-indexed chunk_index (continuing from
    `start_index`, so a caller building a full-document chunk list can keep
    chunk_index unique and increasing across pages if it wants to, or reset
    per page — this function doesn't impose either policy).

    Splits on paragraph boundaries where possible so a chunk doesn't cut a
    sentence in half more than necessary; falls back to a hard character
    split for a single huge paragraph.
    """
    if chunk_chars <= 0:
        raise ValueError("chunk_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= chunk_chars:
        raise ValueError("overlap_chars must be non-negative and less than chunk_chars")

    stripped = text.strip()
    if not stripped:
        return []

    chunks: list[str] = []
    pos = 0
    length = len(stripped)
    step = chunk_chars - overlap_chars
    while pos < length:
        end = min(pos + chunk_chars, length)
        # Prefer to break on the last paragraph/sentence boundary inside the window,
        # so chunks read as whole thoughts rather than arbitrary character cuts.
        if end < length:
            window = stripped[pos:end]
            break_at = max(window.rfind("\n\n"), window.rfind(". "))
            if break_at > chunk_chars * 0.4:  # don't shrink a chunk to near-nothing for a boundary near the start
                end = pos + break_at + 1
        chunk_str = stripped[pos:end].strip()
        if chunk_str:
            chunks.append(chunk_str)
        if end >= length:
            break
        pos += step if end - pos >= step else end - pos  # guarantee forward progress

    return [
        Chunk(page_number=page_number, chunk_index=start_index + i, content=c)
        for i, c in enumerate(chunks)
    ]


def chunk_pages(pages: list[PageText], chunk_chars: int = 1500, overlap_chars: int = 200) -> list[Chunk]:
    """Chunk every page of a document, with chunk_index reset to 0 at the
    start of each page (matching the DB's unique (document_id, page_number,
    chunk_index) constraint — chunk_index only needs to be unique within a page).
    """
    out: list[Chunk] = []
    for page in pages:
        out.extend(chunk_text(page.text, page.page_number, chunk_chars, overlap_chars, start_index=0))
    return out
