"""Where things live on disk.

practice.duckdb is disposable: `python -m tutor.datagen` rebuilds it at any time.
attempts.duckdb is your history: nothing in the data generator ever opens it.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("CODING_TUTOR_DATA_DIR", REPO_ROOT / "data"))
PRACTICE_DB = DATA_DIR / "practice.duckdb"
ATTEMPTS_DB = DATA_DIR / "attempts.duckdb"
PROBLEMS_DIR = REPO_ROOT / "problems"
