from __future__ import annotations

import os
import sys
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

from utils import find_project_root, search_keyword


def get_db_path() -> Path:
    root = find_project_root(Path(__file__).resolve())
    db_dir = root / "Database"
    db_dir.mkdir(exist_ok=True)
    return db_dir / "catalyst_data.db"


def init_db(db_path: Path) -> None:
    """
    Create table if it doesn't exist + add a UNIQUE constraint to prevent duplicates.
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS search_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT NOT NULL,
            page INTEGER NOT NULL,
            snippet TEXT NOT NULL,
            keyword TEXT NOT NULL,
            run_timestamp TEXT NOT NULL,
            UNIQUE(file_name, page, snippet, keyword)
        );
        """
    )
    conn.commit()
    conn.close()


def save_results_to_db(results: List[Dict], keyword: str, db_path: Path) -> int:
    """
    Insert results into SQLite with INSERT OR IGNORE (dedupe).
    Returns number of attempted inserts (SQLite dedupe may ignore some).
    """
    if not results:
        return 0

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    ts = datetime.now().isoformat(timespec="seconds")

    rows = [
        (r["file"], int(r["page"]), r["snippet"], keyword, ts)
        for r in results
    ]

    cur.executemany(
        """
        INSERT OR IGNORE INTO search_results (file_name, page, snippet, keyword, run_timestamp)
        VALUES (?, ?, ?, ?, ?);
        """,
        rows,
    )

    conn.commit()
    conn.close()
    return len(rows)


def run_folder_keyword_search(
    keyword: str,
    folder_path: Optional[str] = None,
    save: bool = True,
) -> List[Dict]:
    """
    Search all PDFs in a folder for a keyword.
    - If folder_path is None, it will auto-use <project_root>/Data if it exists.
    - Returns JSON-friendly list of dict results.
    """
    root = find_project_root(Path(__file__).resolve())
    default_folder = root / "Data"

    if folder_path is None:
        folder = default_folder
    else:
        folder = Path(folder_path).expanduser().resolve()

    if not folder.exists() or not folder.is_dir():
        raise ValueError(f"Folder not found or not a directory: {folder}")

    db_path = get_db_path()
    if save:
        init_db(db_path)

    all_results: List[Dict] = []
    for pdf in sorted(folder.glob("*.pdf")):
        try:
            matches = search_keyword(str(pdf), keyword)
            all_results.extend(matches)
        except Exception as e:
            # Don't kill the whole run if one PDF is bad
            all_results.append(
                {
                    "file": pdf.name,
                    "page": -1,
                    "snippet": f"[ERROR reading PDF: {e}]",
                }
            )

    if save and all_results:
        save_results_to_db(all_results, keyword, db_path)

    return all_results


def main() -> None:
    """
    New CLI usage:
      python keyword_search.py <keyword> [folder_path]

    If folder_path is omitted, it auto-searches <project_root>/Data.
    """
    if len(sys.argv) < 2:
        print("Usage: python keyword_search.py <keyword> [folder_path]")
        print("If folder_path is omitted, it searches your project's Data/ folder.")
        return

    keyword = sys.argv[1]
    folder_path = sys.argv[2] if len(sys.argv) >= 3 else None

    try:
        results = run_folder_keyword_search(keyword=keyword, folder_path=folder_path, save=True)
    except Exception as e:
        print(f"Error: {e}")
        return

    if not results:
        print("\nNo matches found.")
        return

    print("\n=== Matches Found ===")
    for r in results:
        print(f"\nFile: {r['file']}")
        print(f"Page: {r['page']}")
        print(f"Snippet: {r['snippet']}")

    print(f"\nSaved matches into SQLite at:\n{get_db_path()}")


if __name__ == "__main__":
    main()

