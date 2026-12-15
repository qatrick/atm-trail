"""Normalize country / admin area / coords on events.json and SQLite."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from event_geo import enrich_events  # noqa: E402
from scrape_events import DB_PATH, OUT_JSON, ensure_schema, log  # noqa: E402


def main() -> None:
    raw = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    enriched = enrich_events(raw)
    OUT_JSON.write_text(
        json.dumps(enriched, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    with_region = sum(1 for e in enriched if e.get("region"))
    with_coords = sum(1 for e in enriched if e.get("lat") is not None)
    log(
        f"enriched {len(enriched)} events: "
        f"region={with_region} coords={with_coords}"
    )

    conn = sqlite3.connect(DB_PATH, timeout=120)
    conn.execute("PRAGMA journal_mode=WAL")
    ensure_schema(conn)
    conn.execute("DELETE FROM events")
    for e in enriched:
        conn.execute(
            """
            INSERT INTO events (
              season, calendar, name, country, country_code, region, locality,
              lat, lng,
              date_label, date_start, distances, notes, status,
              championship, grandmaster, is_final, is_gm_only,
              announcement_url, report_url, results_url, source_url, raw
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                e["season"],
                e["calendar"],
                e["name"],
                e["country"],
                e["country_code"],
                e.get("region") or "",
                e.get("locality") or "",
                e.get("lat"),
                e.get("lng"),
                e["date_label"],
                e["date_start"],
                e["distances"],
                e["notes"],
                e["status"],
                e["championship"],
                e["grandmaster"],
                e["is_final"],
                e["is_gm_only"],
                e.get("announcement_url") or "",
                e.get("report_url") or "",
                e.get("results_url") or "",
                e["source_url"],
                e.get("raw") or "",
            ),
        )
    conn.commit()

    # Coverage by season
    rows = conn.execute(
        """
        SELECT season,
               COUNT(*) AS n,
               SUM(CASE WHEN region IS NOT NULL AND region != '' THEN 1 ELSE 0 END) AS with_region,
               SUM(CASE WHEN lat IS NOT NULL THEN 1 ELSE 0 END) AS with_coords
        FROM events
        GROUP BY season
        ORDER BY season DESC
        """
    ).fetchall()
    for season, n, wr, wc in rows:
        log(f"  S{season}: {n} events, region={wr}, coords={wc}")

    # Spot-check a few known places
    for name in ("Buff Epic Ultimate Trails of Penang (100 km)", "Kokol Ultra", "Izu Trail Journey"):
        sample = conn.execute(
            "SELECT country, region, locality, lat, lng FROM events WHERE name LIKE ? LIMIT 1",
            (f"%{name.split('(')[0].strip()}%",),
        ).fetchone()
        log(f"  check {name[:40]!r}: {sample}")
    conn.close()


if __name__ == "__main__":
    main()
