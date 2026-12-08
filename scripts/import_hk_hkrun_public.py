#!/usr/bin/env python3
"""Import public hkrun.com Best-HK name+id pairs only (no paid/results scrape)."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from html import unescape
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
    split_latin_cjk,
    summarize,
    upsert_account,
    upsert_link,
)

SOURCE = "hkrun"
ROAD_LIST = "https://www.hkrun.com/en/races/road-race-list"
TRAIL_LIST = "https://www.hkrun.com/en/races/trail-race-list"
HOME = "https://www.hkrun.com/en/home"
PROFILE = "https://www.hkrun.com/en/road-race/runner-details/runner-id/{rid}"


def fetch(url: str, timeout: int = 90) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_best_hk(html: str) -> dict[str, dict]:
    """Map runner_id -> {name, times[], pages}.

    Road/trail list pages expose Best HK Based names as links to runner-id profiles.
    Anchors are often unquoted and include <br> before the time.
    """
    found: dict[str, dict] = {}
    for m in re.finditer(
        r'href\s*=\s*["\']?([^"\'>\s]*runner-id/(\d+)[^"\'>\s]*)["\']?[^>]*>(.*?)</a>',
        html,
        re.I | re.S,
    ):
        href, rid, inner = m.group(1), m.group(2), m.group(3)
        text = unescape(re.sub(r"<[^>]+>", " ", inner))
        text = re.sub(r"\s+", " ", text).strip()
        times = re.findall(r"\((\d{2}:\d{2}:\d{2})\)", text)
        name = re.sub(r"\(\d{2}:\d{2}:\d{2}\)", " ", text)
        name = re.sub(r"\s+", " ", name).strip(" -|,")
        if not name or name.isdigit():
            continue
        entry = found.setdefault(
            rid,
            {"runner_id": rid, "name": name, "times": [], "href": href},
        )
        if len(name) > len(entry["name"]):
            entry["name"] = name
        for t in times:
            if t not in entry["times"]:
                entry["times"].append(t)
    return found


def main() -> None:
    init_db()
    pages = {
        "road_race_list": ROAD_LIST,
        "trail_race_list": TRAIL_LIST,
        "home": HOME,  # public teaser name+id links only
    }
    merged: dict[str, dict] = {}
    for label, url in pages.items():
        print(f"fetching public {label} ...", flush=True)
        try:
            html = fetch(url)
        except Exception as exc:  # noqa: BLE001 — keep seed pipeline resilient
            print(f"  WARN skip {label}: {exc}", flush=True)
            continue
        batch = parse_best_hk(html)
        print(f"  runners={len(batch)}", flush=True)
        for rid, info in batch.items():
            if rid not in merged:
                merged[rid] = {**info, "pages": [label]}
            else:
                if len(info["name"]) > len(merged[rid]["name"]):
                    merged[rid]["name"] = info["name"]
                for t in info["times"]:
                    if t not in merged[rid]["times"]:
                        merged[rid]["times"].append(t)
                if label not in merged[rid]["pages"]:
                    merged[rid]["pages"].append(label)

    stats = {"pages": list(pages), "runners_seen": len(merged)}
    with connect() as conn:
        linked = 0
        for rid, info in sorted(merged.items(), key=lambda x: int(x[0])):
            latin, cjk = split_latin_cjk(info["name"])
            if not latin and not cjk:
                continue
            pid = ensure_person(
                conn,
                display_name=latin or cjk,
                display_name_cjk=cjk or None,
                notes="seeded from hkrun public Best-HK lists",
            )
            if latin:
                add_name_variant(conn, pid, latin, "latin", source=SOURCE)
            if cjk:
                add_name_variant(conn, pid, cjk, "cjk", source=SOURCE)
            aid = upsert_account(
                conn,
                source=SOURCE,
                external_id=rid,
                profile_url=PROFILE.format(rid=rid),
                raw_name=latin or info["name"],
                raw_name_cjk=cjk or None,
                raw_extra={
                    "pages": info.get("pages"),
                    "sample_best_times": info.get("times", [])[:5],
                },
            )
            upsert_link(
                conn,
                person_id=pid,
                account_id=aid,
                confidence="catalog",
                method="hkrun_public_best_list",
                status="accepted",
                evidence={"pages": info.get("pages")},
            )
            linked += 1
        stats["linked"] = linked
        stats["db"] = summarize(conn)
        conn.execute(
            """
            INSERT INTO import_run (importer, started_at, finished_at, stats_json)
            VALUES (?,?,?,?)
            """,
            (
                "import_hk_hkrun_public",
                now_iso(),
                now_iso(),
                json.dumps(stats, ensure_ascii=False),
            ),
        )
        conn.commit()
        print(json.dumps(stats["db"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
