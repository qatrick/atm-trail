#!/usr/bin/env python3
"""Demote guess/weak/review DUV & RTS match statuses on ATM grandmasters.db.

Does not delete URLs; prefixes status with proposed_ so they are not treated as
accepted links. Leaves the ATM UI schema intact.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "grandmasters.db"

WEAK_DUV = (
    "guess",
    "guess_weak",
    "review",
    "ambiguous_close",
    "suspect",
)
WEAK_RTS = ("weak", "review")


def demote(conn: sqlite3.Connection, column: str, weak: tuple[str, ...]) -> int:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(runners)")}
    if column not in cols:
        print(f"skip missing column {column}")
        return 0
    n = 0
    for status in weak:
        cur = conn.execute(
            f"""
            UPDATE runners
            SET {column}=?
            WHERE {column}=?
            """,
            (f"proposed_{status}", status),
        )
        n += cur.rowcount
    return n


def main() -> None:
    if not DB.exists():
        raise SystemExit(f"missing {DB}")
    conn = sqlite3.connect(DB)
    duv = demote(conn, "duv_match_status", WEAK_DUV)
    rts = demote(conn, "rts_match_status", WEAK_RTS)
    conn.commit()
    print(f"demoted duv={duv} rts={rts}")
    rows = conn.execute(
        """
        SELECT duv_match_status, COUNT(*) FROM runners
        WHERE duv_match_status LIKE 'proposed_%'
        GROUP BY 1 ORDER BY 2 DESC
        """
    ).fetchall()
    print("duv proposed:", rows)
    rows = conn.execute(
        """
        SELECT rts_match_status, COUNT(*) FROM runners
        WHERE rts_match_status LIKE 'proposed_%'
        GROUP BY 1 ORDER BY 2 DESC
        """
    ).fetchall()
    print("rts proposed:", rows)
    conn.close()


if __name__ == "__main__":
    main()
