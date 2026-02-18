"""
run_pipeline.py

Complete pipeline to:
- Initialize SQLite database
- Load data from CSVs
- Run sample queries
- Export AI-ready training data
- Split into train/test

Fixes included:
- create_database() restored (was commented out)
- REQUIRED_FILES matches what you actually load
- Better path handling (project root auto-detect)
- Raises errors instead of sys.exit() in core checks
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pandas as pd

try:
    from sklearn.model_selection import train_test_split
except Exception:
    train_test_split = None  # allows script to run without sklearn, splitting will error with message

from utils import find_project_root


# 1) Setup paths

ROOT = find_project_root(Path(__file__).resolve())
DATA_DIR = ROOT / "Data"
DB_DIR = ROOT / "Database"
OUTPUT_DIR = ROOT / "outputs"

DB_FILE = DB_DIR / "catalyst_data.db"

for folder in (DB_DIR, OUTPUT_DIR):
    folder.mkdir(exist_ok=True)


# 2) Required CSVs (match what we load below)
REQUIRED_FILES = ["papers.csv", "catalysts.csv", "experiments.csv", "predictions.csv"]


def check_required_files() -> None:
    missing = [str(DATA_DIR / f) for f in REQUIRED_FILES if not (DATA_DIR / f).exists()]
    if missing:
        raise FileNotFoundError("Missing required CSV files:\n" + "\n".join(missing))


# 3) Database schema

def create_database() -> None:
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS Papers (
            paper_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT UNIQUE,
            source TEXT,
            year INTEGER,
            keywords TEXT
        );

        CREATE TABLE IF NOT EXISTS Catalysts (
            catalyst_id INTEGER PRIMARY KEY AUTOINCREMENT,
            paper_id INTEGER,
            metal TEXT,
            support TEXT,
            temperature REAL,
            pressure REAL,
            yield REAL,
            FOREIGN KEY(paper_id) REFERENCES Papers(paper_id),
            UNIQUE(paper_id, metal, support, temperature, pressure)
        );

        CREATE TABLE IF NOT EXISTS Predictions (
            prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            catalyst_id INTEGER,
            predicted_yield REAL,
            confidence REAL,
            FOREIGN KEY(catalyst_id) REFERENCES Catalysts(catalyst_id),
            UNIQUE(catalyst_id)
        );

        CREATE TABLE IF NOT EXISTS Experiments (
            experiment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            metal TEXT,
            support TEXT,
            yield REAL,
            conditions TEXT,
            UNIQUE(metal, support, conditions)
        );

        CREATE INDEX IF NOT EXISTS idx_papers_year ON Papers(year);
        CREATE INDEX IF NOT EXISTS idx_predictions_catalyst ON Predictions(catalyst_id);
        """
    )
    conn.commit()
    conn.close()
    print("✅ Database and tables created successfully.\n")


# 4) Loaders

def load_csv_to_table(csv_file: Path, table_name: str) -> None:
    df = pd.read_csv(csv_file)
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    # If Catalysts contains paper_title, link to Papers
    if table_name == "Catalysts" and "paper_title" in df.columns:
        for title in df["paper_title"].dropna().unique():
            cur.execute("INSERT OR IGNORE INTO Papers (title) VALUES (?)", (title,))
        conn.commit()

        paper_ids = {row[1]: row[0] for row in cur.execute("SELECT paper_id, title FROM Papers")}
        df["paper_id"] = df["paper_title"].map(paper_ids)
        df = df.drop(columns=["paper_title"])

    cols = df.columns.tolist()
    placeholders = ", ".join(["?"] * len(cols))
    cols_joined = ", ".join(cols)

    for row in df.itertuples(index=False):
        cur.execute(
            f"INSERT OR IGNORE INTO {table_name} ({cols_joined}) VALUES ({placeholders})",
            tuple(row),
        )

    conn.commit()
    conn.close()
    print(f"✅ Loaded {len(df)} rows into {table_name} from {csv_file.name}\n")


def load_predictions(csv_file: Path) -> None:
    df = pd.read_csv(csv_file)
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    catalyst_map = {
        (row[1], row[2]): row[0]
        for row in cur.execute("SELECT catalyst_id, metal, support FROM Catalysts")
    }

    # map (metal, support) -> catalyst_id
    df["catalyst_id"] = df.apply(
        lambda x: catalyst_map.get((x.get("metal"), x.get("support"))),
        axis=1,
    )
    df = df.dropna(subset=["catalyst_id"])

    # keep only what Predictions table needs
    keep_cols = ["catalyst_id", "predicted_yield", "confidence"]
    df = df[keep_cols]

    for row in df.itertuples(index=False):
        cur.execute(
            "INSERT OR IGNORE INTO Predictions (catalyst_id, predicted_yield, confidence) VALUES (?, ?, ?)",
            (int(row.catalyst_id), float(row.predicted_yield), float(row.confidence)),
        )

    conn.commit()
    conn.close()
    print(f"✅ Loaded {len(df)} predictions from {csv_file.name}\n")


# 5) Queries & Exports

def export_joined_data() -> Path:
    conn = sqlite3.connect(DB_FILE)
    query = """
    SELECT
        C.catalyst_id,
        C.metal,
        C.support,
        C.temperature,
        C.pressure,
        C.yield AS experimental_yield,
        P.predicted_yield,
        P.confidence,
        E.conditions
    FROM Catalysts C
    LEFT JOIN Predictions P ON C.catalyst_id = P.catalyst_id
    LEFT JOIN Experiments E ON C.metal = E.metal AND C.support = E.support
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    output = OUTPUT_DIR / "joined_data.csv"
    df.to_csv(output, index=False)
    print(f"✅ Exported joined dataset to {output}\n")
    return output


def split_train_test(csv_file: Path, test_size: float = 0.2) -> None:
    if train_test_split is None:
        raise RuntimeError("scikit-learn is not installed. Install it with: pip install scikit-learn")

    df = pd.read_csv(csv_file)
    train, test = train_test_split(df, test_size=test_size, random_state=42)

    train_path = OUTPUT_DIR / "train_data.csv"
    test_path = OUTPUT_DIR / "test_data.csv"

    train.to_csv(train_path, index=False)
    test.to_csv(test_path, index=False)

    print(f"✅ Split data into Train ({len(train)}) and Test ({len(test)})")
    print(f"   Train: {train_path}")
    print(f"   Test:  {test_path}\n")


def verify_tables() -> None:
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    tables = ["Papers", "Catalysts", "Predictions", "Experiments"]
    print("Table row counts:")
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        count = cur.fetchone()[0]
        print(f" - {t}: {count} rows")
    conn.close()
    print("✅ Verification complete.\n")


# 6) Run pipeline

if __name__ == "__main__":
    print("\nStarting Catalyst Database Build Pipeline...\n")

    check_required_files()
    print("✅ Folder and file check complete.\n")

    create_database()
    load_csv_to_table(DATA_DIR / "papers.csv", "Papers")
    load_csv_to_table(DATA_DIR / "catalysts.csv", "Catalysts")
    load_csv_to_table(DATA_DIR / "experiments.csv", "Experiments")
    load_predictions(DATA_DIR / "predictions.csv")

    verify_tables()

    export_file = export_joined_data()
    split_train_test(export_file)

    print("🎉 Pipeline complete! Outputs are in the /outputs folder.\n")
