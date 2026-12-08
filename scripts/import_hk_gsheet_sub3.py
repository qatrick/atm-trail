#!/usr/bin/env python3
"""Import HKRunners sub-3 marathon sheet → Person + Latin/CJK name variants.

No durable source account ids — catalog seed only (name variants / person merge).
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.hk_db import connect, init_db  # noqa: E402
from hk_identity import (  # noqa: E402
    UA,
    add_name_variant,
    ensure_person,
    now_iso,
    summarize,
)

SHEET_ID = "1r0_vk73QP7t7OomSjv1BetwjXLRz6YCAPlvT9Ba2koU"
TABS = ["2016", "2015", "2014", "2013", "2012", "2011", "2010", "2009"]
SOURCE = "catalog:hkrunners_sub3"


def fetch_tab_csv(tab: str) -> str:
    q = urllib.parse.urlencode({"tqx": "out:csv", "sheet": tab})
    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_rows(raw: str) -> list[dict]:
    rows = list(csv.reader(io.StringIO(raw)))
    header_idx = None
    header: list[str] = []
    for i, r in enumerate(rows[:8]):
        cells = [c.strip() for c in r]
        joined = "|".join(cells).lower()
        if "name" in joined and (
            "chinese" in joined or "time" in joined or "event" in joined
        ):
            header = cells
            if header and header[0].lower().endswith("name") and header[0].lower() != "name":
                header[0] = "Name"
            header_idx = i
            break
    if header_idx is None:
        return []

    def find(*opts: str) -> int | None:
        lower = [h.lower() for h in header]
        for o in opts:
            for i, h in enumerate(lower):
                if o in h:
                    return i
        return None

    i_name = find("name")
    i_chi = find("chinese")
    i_time = find("official") or find("time")
    i_date = find("date")
    i_event = find("event")
    out: list[dict] = []
    for r in rows[header_idx + 1 :]:
        if not any(c.strip() for c in r):
            continue

        def get(i: int | None) -> str:
            if i is None or i >= len(r):
                return ""
            return r[i].strip()

        name = get(i_name)
        if not name or re.fullmatch(r"\d+:\d{2}:\d{2}", name):
            continue
        chi = get(i_chi)
        if re.fullmatch(r"\d+:\d{2}:\d{2}", chi or ""):
            chi = ""
        out.append(
            {
                "name": name,
                "chinese": chi,
                "time": get(i_time),
                "date": get(i_date),
                "event": get(i_event),
            }
        )
    return out


def main() -> None:
    init_db()
    stats: dict = {"tabs": []}
    with connect() as conn:
        before = summarize(conn)
        for tab in TABS:
            print(f"importing sub3 tab {tab} ...", flush=True)
            rows = parse_rows(fetch_tab_csv(tab))
            for row in rows:
                pid = ensure_person(
                    conn,
                    display_name=row["name"],
                    display_name_cjk=row["chinese"] or None,
                    notes=f"seeded from {SOURCE}",
                )
                add_name_variant(
                    conn, pid, row["name"], "latin", source=f"{SOURCE}:{tab}"
                )
                if row["chinese"]:
                    add_name_variant(
                        conn, pid, row["chinese"], "cjk", source=f"{SOURCE}:{tab}"
                    )
            stats["tabs"].append({"tab": tab, "rows": len(rows)})
            print(f"  rows={len(rows)}", flush=True)
        after = summarize(conn)
        stats["before"] = before
        stats["after"] = after
        conn.execute(
            """
            INSERT INTO import_run (importer, started_at, finished_at, stats_json)
            VALUES (?,?,?,?)
            """,
            (
                "import_hk_gsheet_sub3",
                now_iso(),
                now_iso(),
                json.dumps(stats, ensure_ascii=False),
            ),
        )
        conn.commit()
        print(json.dumps(after, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
