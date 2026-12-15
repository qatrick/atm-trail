"""Scrape DUV personal result pages into SQLite duv_results."""
from __future__ import annotations

import html as htmlmod
import json
import re
import sqlite3
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "grandmasters.db"
UA = "Mozilla/5.0 (compatible; ATM-Grandmaster-Archive/1.0)"

EVENT_RE = re.compile(
    r"<td[^>]*>(?P<date>[\d\.\-]+)</td>\s*"
    r"<td[^>]*colspan='3'><a href='getresultevent\.php\?event=(?P<eid>\d+)'>"
    r"(?P<label>.*?)</a></td>\s*"
    r"<td[^>]*>(?P<dist>[^<]*)</td>",
    re.I | re.S,
)


def log(msg: str) -> None:
    print(msg, flush=True)


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS duv_results (
          id INTEGER PRIMARY KEY,
          runner_id INTEGER NOT NULL REFERENCES runners(id) ON DELETE CASCADE,
          duv_event_id TEXT,
          date_label TEXT,
          raced_on TEXT,
          name TEXT NOT NULL,
          country_code TEXT,
          distances TEXT,
          finish_time TEXT,
          UNIQUE(runner_id, duv_event_id)
        );
        CREATE INDEX IF NOT EXISTS idx_duv_results_runner ON duv_results(runner_id);
        """
    )


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read().decode("utf-8", errors="replace")


def raced_on_from_date(date_label: str) -> str | None:
    ys = re.findall(r"(20\d{2})", date_label or "")
    if not ys:
        return None
    year = ys[-1]
    # try day.month.year or month.year fragments
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})$", (date_label or "").split("-")[-1].strip())
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m2 = re.search(r"(\d{1,2})\.(\d{4})$", (date_label or "").split("-")[-1].strip())
    if m2:
        return f"{m2.group(2)}-{int(m2.group(1)):02d}"
    return year


def parse_duv_html(html: str) -> list[dict]:
    rows: list[dict] = []
    for m in EVENT_RE.finditer(html):
        label = htmlmod.unescape(re.sub(r"<[^>]+>", "", m.group("label"))).strip()
        dist = htmlmod.unescape(m.group("dist")).strip()
        date = m.group("date")
        ccm = re.search(r"\(([A-Z]{3})\)\s*$", label)
        cc = ccm.group(1) if ccm else ""
        name = re.sub(r"\s*\([A-Z]{3}\)\s*$", "", label).strip()
        # finish time on following result row
        tail = html[m.end() : m.end() + 600]
        tm = re.search(
            r"<td[^>]*>(?P<time>\d+:\d+:\d+[^<]*)</td>\s*<td[^>]*>[^<]+,</td>",
            tail,
            re.I | re.S,
        )
        finish = ""
        if tm:
            finish = re.sub(r"\s*h$", "", tm.group("time").strip())
        rows.append(
            {
                "duv_event_id": m.group("eid"),
                "date_label": date,
                "raced_on": raced_on_from_date(date),
                "name": name,
                "country_code": cc,
                "distances": dist,
                "finish_time": finish,
            }
        )
    return rows


def upsert_results(conn: sqlite3.Connection, runner_id: int, rows: list[dict]) -> int:
    conn.execute("DELETE FROM duv_results WHERE runner_id = ?", (runner_id,))
    n = 0
    for r in rows:
        conn.execute(
            """
            INSERT OR REPLACE INTO duv_results (
              runner_id, duv_event_id, date_label, raced_on, name,
              country_code, distances, finish_time
            ) VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                runner_id,
                r.get("duv_event_id"),
                r.get("date_label"),
                r.get("raced_on"),
                r["name"],
                r.get("country_code") or "",
                r.get("distances") or "",
                r.get("finish_time") or "",
            ),
        )
        n += 1
    return n


def main(limit: int | None = None, only_id: int | None = None) -> None:
    conn = sqlite3.connect(DB_PATH, timeout=120)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
    q = """
        SELECT id, name, duv_runner_id, duv_url
        FROM runners
        WHERE duv_runner_id IS NOT NULL AND duv_runner_id != ''
        ORDER BY id
    """
    runners = list(conn.execute(q))
    if only_id is not None:
        runners = [r for r in runners if r["id"] == only_id]
    if limit is not None:
        runners = runners[:limit]

    for i, r in enumerate(runners, 1):
        url = r["duv_url"] or (
            f"https://statistik.d-u-v.org/getresultperson.php?runner={r['duv_runner_id']}&language=EN"
        )
        log(f"[{i}/{len(runners)}] {r['name']} {url}")
        try:
            html = fetch(url)
            rows = parse_duv_html(html)
            n = upsert_results(conn, r["id"], rows)
            conn.commit()
            log(f"  -> {n} results")
        except Exception as exc:
            log(f"  FAIL {exc}")
        time.sleep(0.35)
    conn.close()


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--runner-id", type=int, default=None)
    args = ap.parse_args()
    main(limit=args.limit, only_id=args.runner_id)
