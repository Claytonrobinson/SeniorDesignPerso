from __future__ import annotations

import os
from pathlib import Path
from typing import List, Dict, Tuple, Optional

import pdfplumber


def find_project_root(start: Optional[Path] = None) -> Path:
    """
    Walk upward from `start` (or this file) to find a folder that contains
    Database/ or Data/. This prevents fragile relative paths.
    """
    if start is None:
        start = Path(__file__).resolve()

    if start.is_file():
        start = start.parent

    cur = start
    for _ in range(8):  # avoid infinite loops
        if (cur / "Database").exists() or (cur / "Data").exists():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent

    # fallback: just return original
    return start


def extract_text_from_pdf(pdf_path: str) -> List[Tuple[int, str]]:
    """
    Extract text from each page of a PDF.
    Returns a list of tuples: (page_number, page_text).
    """
    pages: List[Tuple[int, str]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            pages.append((i, text))
    return pages


def search_keyword(
    pdf_path: str,
    keyword: str,
    context_chars: int = 60,
) -> List[Dict]:
    """
    Case-insensitive substring search.
    Returns JSON-friendly dicts: {"file","page","snippet"}.
    """
    keyword = (keyword or "").strip()
    if not keyword:
        return []

    results: List[Dict] = []
    pages = extract_text_from_pdf(pdf_path)

    keyword_lower = keyword.lower()

    for page_num, text in pages:
        text_lower = text.lower()

        start_idx = 0
        while True:
            idx = text_lower.find(keyword_lower, start_idx)
            if idx == -1:
                break

            start = max(idx - context_chars, 0)
            end = min(idx + len(keyword_lower) + context_chars, len(text))
            snippet = text[start:end].replace("\n", " ").strip()

            results.append(
                {
                    "file": os.path.basename(pdf_path),
                    "page": page_num,
                    "snippet": snippet,
                }
            )

            # move forward (allow overlapping matches if you want by using idx+1)
            start_idx = idx + len(keyword_lower)

    return results

