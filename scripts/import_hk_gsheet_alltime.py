#!/usr/bin/env python3
"""Import HK road all-time Google Sheet → Person + WA / gsheet accounts."""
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
    extract_wa_id,
    find_person_by_account,
    now_iso,
    summarize,
    upsert_account,
    upsert_link,
)

SHEET_ID = "1N2XdqeHUFh0vcBZ2IvxJRir2K0lT7JQJBJe09u1NnJ0"
TABS = [
    "W-Half Marathon",
    "M-Half Marathon",
    "W-Marathon",
    "M-Marathon",
    "W-10K",
    "M-10K",
]
SOURCE_GSHEET = "gsheet:hk-road-alltime"
SOURCE_WA = "worldathletics"
SOURCE_IG = "instagram"


def fetch_tab_csv(tab: str) -> str:
    q = urllib.parse.urlencode({"tqx": "out:csv", "sheet": tab})
    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def gender_from_tab(tab: str) -> str | None:
    if tab.startswith("W-"):
        return "F"
    if tab.startswith("M-"):
        return "M"
    return None


def parse_rows(raw: str) -> tuple[list[str], list[dict]]:
    rows = list(csv.reader(io.StringIO(raw)))
    if not rows:
        return [], []
    # header may be glued to preamble in col0
    header = None
    start = 0
    for i, r in enumerate(rows[:5]):
        joined = "|".join(c.strip() for c in r)
        if re.search(r"\bName\b", joined, re.I) and re.search(r"\bRank\b", joined, re.I):
            header = [c.strip() for c in r]
            # fix first cell if preamble glued
            if header and "Rank" in header[0] and header[0] != "Rank":
                header[0] = "Rank"
            start = i + 1
            break
    if not header:
        return [], []

    def col(*names: str) -> int | None:
        lower = [h.lower() for h in header]
        for name in names:
            for i, h in enumerate(lower):
                if name in h:
                    return i
        return None

    idx = {
        "rank": col("rank"),
        "name": col("name"),
        "chi": col("chi", "chinese"),
        "time": col("h:mm", "time"),
        "date": col("date"),
        "comp": col("competition", "event"),
        "place": col("place"),
        "ig": col("instagram"),
        "wa": col("wa profile", "wa"),
    }
    out = []
    for r in rows[start:]:
        if not any(c.strip() for c in r):
            continue
        name = r[idx["name"]].strip() if idx["name"] is not None and idx["name"] < len(r) else ""
        if not name or name.lower() == "name":
            continue

        def get(key: str) -> str:
            i = idx[key]
            if i is None or i >= len(r):
                return ""
            return r[i].strip()

        out.append(
            {
                "rank": get("rank"),
                "name": name,
                "chi": get("chi"),
                "time": get("time"),
                "date": get("date"),
                "competition": get("comp"),
                "place": get("place"),
                "instagram": get("ig"),
                "wa_profile": get("wa"),
            }
        )
    return header, out


def import_tab(conn, tab: str) -> dict:
    raw = fetch_tab_csv(tab)
    _, rows = parse_rows(raw)
    gender = gender_from_tab(tab)
    people = accounts_wa = accounts_gs = accounts_ig = links = 0
    for row in rows:
        wa_id = extract_wa_id(row["wa_profile"])
        pid = find_person_by_account(conn, SOURCE_WA, wa_id) if wa_id else None
        if pid is None:
            pid = ensure_person(
                conn,
                display_name=row["name"],
                display_name_cjk=row["chi"] or None,
                gender=gender,
                notes=f"seeded from {SOURCE_GSHEET} / {tab}",
            )
        else:
            add_name_variant(conn, pid, row["name"], "latin", source=SOURCE_GSHEET)
            if row["chi"]:
                add_name_variant(conn, pid, row["chi"], "cjk", source=SOURCE_GSHEET)
            if gender:
                conn.execute(
                    """
                    UPDATE person SET gender=COALESCE(gender, ?), updated_at=?
                    WHERE id=?
                    """,
                    (gender, now_iso(), pid),
                )
        people += 1
        add_name_variant(conn, pid, row["name"], "latin", source=SOURCE_GSHEET)
        if row["chi"]:
            add_name_variant(conn, pid, row["chi"], "cjk", source=SOURCE_GSHEET)

        # provenance account for this ranking row (not a durable person id)
        rank = row["rank"] or row["time"] or "row"
        if not str(rank).strip():
            rank = "row"
        gsid = f"{tab}:{rank}:{row['name']}".lower()
        gsid = re.sub(r"\s+", " ", gsid).strip()
        # skip duplicate blank-rank noise if we already linked same tab+name with a real rank
        aid_gs = upsert_account(
            conn,
            source=SOURCE_GSHEET,
            external_id=gsid[:240],
            profile_url=f"https://docs.google.com/spreadsheets/d/{SHEET_ID}",
            raw_name=row["name"],
            raw_name_cjk=row["chi"] or None,
            raw_extra={"tab": tab, **row},
        )
        accounts_gs += 1
        upsert_link(
            conn,
            person_id=pid,
            account_id=aid_gs,
            confidence="catalog",
            method="gsheet_alltime_row",
            status="accepted",
            evidence={"tab": tab, "rank": row["rank"]},
        )
        links += 1

        if wa_id:
            aid = upsert_account(
                conn,
                source=SOURCE_WA,
                external_id=wa_id,
                profile_url=row["wa_profile"],
                raw_name=row["name"],
                raw_name_cjk=row["chi"] or None,
            )
            accounts_wa += 1
            upsert_link(
                conn,
                person_id=pid,
                account_id=aid,
                confidence="catalog",
                method="gsheet_wa_profile",
                status="accepted",
                evidence={"tab": tab, "wa_url": row["wa_profile"]},
            )
            links += 1

        ig = row["instagram"]
        if ig and "instagram.com" in ig:
            m = re.search(r"instagram\.com/([^/?#\s]+)", ig, re.I)
            handle = m.group(1).strip("/") if m else ig
            aid = upsert_account(
                conn,
                source=SOURCE_IG,
                external_id=handle.lower(),
                profile_url=ig if ig.startswith("http") else f"https://www.instagram.com/{handle}",
                raw_name=row["name"],
            )
            accounts_ig += 1
            upsert_link(
                conn,
                person_id=pid,
                account_id=aid,
                confidence="catalog",
                method="gsheet_instagram",
                status="accepted",
                evidence={"tab": tab, "consent_column": True},
            )
            links += 1

    return {
        "tab": tab,
        "rows": len(rows),
        "touch_people": people,
        "accounts_wa": accounts_wa,
        "accounts_gsheet": accounts_gs,
        "accounts_ig": accounts_ig,
        "links": links,
    }


def main() -> None:
    init_db()
    stats = {"tabs": []}
    with connect() as conn:
        for tab in TABS:
            print(f"importing {tab} ...", flush=True)
            tab_stats = import_tab(conn, tab)
            stats["tabs"].append(tab_stats)
            print(f"  rows={tab_stats['rows']}", flush=True)
        conn.execute(
            "INSERT INTO import_run (importer, started_at, finished_at, stats_json) VALUES (?,?,?,?)",
            ("import_hk_gsheet_alltime", now_iso(), now_iso(), json.dumps(stats, ensure_ascii=False)),
        )
        conn.commit()
        stats["db"] = summarize(conn)
    print(json.dumps(stats["db"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
