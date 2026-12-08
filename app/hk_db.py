"""SQLite access for the HK master runner registry (separate from ATM grandmasters.db)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "hk_runners.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS person (
  id INTEGER PRIMARY KEY,
  display_name TEXT NOT NULL,
  display_name_cjk TEXT,
  gender TEXT,
  home_region TEXT NOT NULL DEFAULT 'HKG',
  notes TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS person_name_variant (
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  script TEXT NOT NULL CHECK (script IN ('latin', 'cjk', 'other')),
  normalized TEXT NOT NULL,
  source TEXT,
  UNIQUE (person_id, normalized, script)
);

CREATE INDEX IF NOT EXISTS idx_person_variant_norm
  ON person_name_variant(normalized);

CREATE TABLE IF NOT EXISTS source_account (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  external_id TEXT NOT NULL,
  profile_url TEXT,
  raw_name TEXT,
  raw_name_cjk TEXT,
  raw_extra TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (source, external_id)
);

CREATE INDEX IF NOT EXISTS idx_source_account_source
  ON source_account(source);

CREATE TABLE IF NOT EXISTS identity_link (
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  account_id INTEGER NOT NULL REFERENCES source_account(id) ON DELETE CASCADE,
  confidence TEXT NOT NULL,
  method TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('accepted', 'proposed', 'rejected', 'superseded')),
  evidence TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (person_id, account_id)
);

CREATE INDEX IF NOT EXISTS idx_identity_link_status
  ON identity_link(status);

CREATE TABLE IF NOT EXISTS import_run (
  id INTEGER PRIMARY KEY,
  importer TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  stats_json TEXT
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    db = path or DB_PATH
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Path | None = None) -> Path:
    db = path or DB_PATH
    with connect(db) as conn:
        conn.executescript(SCHEMA)
        conn.commit()
    return db
