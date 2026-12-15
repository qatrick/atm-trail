"""Import scored GM races (DUV ∩ ATM calendar) into SQLite.

Source: data/gm_races.json (exported from the live archive / reconstruction).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "grandmasters.db"
SRC = ROOT / "data" / "gm_races.json"


def ensure_schema(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(runners)")}
    if "quest_started_on" not in cols:
        conn.execute("ALTER TABLE runners ADD COLUMN quest_started_on TEXT")
    if "gm_counted" not in cols:
        conn.execute("ALTER TABLE runners ADD COLUMN gm_counted INTEGER")
    if "gm_exceptions" not in cols:
        conn.execute("ALTER TABLE runners ADD COLUMN gm_exceptions INTEGER")
    if "duv_alt_runner_ids" not in cols:
        conn.execute("ALTER TABLE runners ADD COLUMN duv_alt_runner_ids TEXT")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS gm_races (
          id INTEGER PRIMARY KEY,
          runner_id INTEGER NOT NULL REFERENCES runners(id) ON DELETE CASCADE,
          event_id INTEGER,
          date_start TEXT,
          event_name TEXT NOT NULL,
          country_code TEXT,
          distance_km REAL,
          finish_time TEXT,
          family TEXT,
          qualifies INTEGER NOT NULL DEFAULT 0,
          counts INTEGER NOT NULL DEFAULT 0,
          count_index INTEGER,
          abroad INTEGER NOT NULL DEFAULT 0,
          match_score REAL,
          results_url TEXT,
          notes TEXT,
          before_quest INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_gm_races_runner ON gm_races(runner_id);
        CREATE INDEX IF NOT EXISTS idx_gm_races_counts ON gm_races(runner_id, counts);
        """
    )


def main() -> None:
    payload = json.loads(SRC.read_text(encoding="utf-8"))
    conn = sqlite3.connect(DB, timeout=120)
    ensure_schema(conn)
    conn.execute("DELETE FROM gm_races")
    n_runners = 0
    n_rows = 0
    for item in payload:
        rid = item["runner_id"]
        alt_ids = item.get("duv_alt_runner_ids") or item.get("duv_runner_ids") or []
        if isinstance(alt_ids, list):
            # store extras beyond primary runners.duv_runner_id
            primary = None
            row = conn.execute(
                "SELECT duv_runner_id FROM runners WHERE id = ?", (rid,)
            ).fetchone()
            if row:
                primary = str(row[0] or "")
            extras = [str(x) for x in alt_ids if str(x) and str(x) != primary]
            alt_json = json.dumps(extras) if extras else None
        else:
            alt_json = None
        conn.execute(
            """
            UPDATE runners
            SET quest_started_on = ?, gm_counted = ?, gm_exceptions = ?,
                duv_alt_runner_ids = COALESCE(?, duv_alt_runner_ids)
            WHERE id = ?
            """,
            (
                item.get("quest_started_on"),
                item.get("gm_counted"),
                item.get("gm_exceptions"),
                alt_json,
                rid,
            ),
        )
        n_runners += 1
        for g in item.get("gm_races") or []:
            conn.execute(
                """
                INSERT INTO gm_races (
                  runner_id, event_id, date_start, event_name, country_code,
                  distance_km, finish_time, family, qualifies, counts, count_index,
                  abroad, match_score, results_url, notes, before_quest
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    rid,
                    g.get("event_id"),
                    g.get("date_start"),
                    g.get("event_name") or "",
                    g.get("country_code") or "",
                    g.get("distance_km"),
                    g.get("finish_time") or "",
                    g.get("family") or "",
                    1 if g.get("qualifies") else 0,
                    1 if g.get("counts") else 0,
                    g.get("count_index"),
                    1 if g.get("abroad") else 0,
                    g.get("match_score"),
                    g.get("results_url") or "",
                    g.get("notes") or "",
                    1 if g.get("before_quest") else 0,
                ),
            )
            n_rows += 1
    conn.commit()
    conn.close()
    print(f"imported gm_races for {n_runners} runners ({n_rows} rows)")


if __name__ == "__main__":
    main()
