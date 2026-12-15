from __future__ import annotations

import os
import sqlite3
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def resolve_db_path() -> Path:
    """Locate grandmasters.db across local + hosted layouts."""
    env = (os.environ.get("ATM_DB_PATH") or "").strip()
    candidates = [
        Path(env) if env else None,
        _ROOT / "data" / "grandmasters.db",
        Path.cwd() / "data" / "grandmasters.db",
        Path(__file__).resolve().parent / "data" / "grandmasters.db",
    ]
    for path in candidates:
        if path and path.is_file():
            return path
    return _ROOT / "data" / "grandmasters.db"


DB_PATH = resolve_db_path()


def connect() -> sqlite3.Connection:
    path = resolve_db_path()
    if not path.is_file():
        raise FileNotFoundError(f"database missing: {path}")
    # Hosted filesystems are often read-only; prefer URI read-only open.
    try:
        conn = sqlite3.connect(
            f"file:{path.resolve().as_posix()}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
    except sqlite3.Error:
        conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def db_available() -> bool:
    try:
        with connect() as conn:
            conn.execute("SELECT 1 FROM runners LIMIT 1").fetchone()
        return True
    except Exception:
        return False
