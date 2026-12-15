"""Geocode a grandmaster's race history for map illustration.

Prefer scored GM races (DUV ∩ ATM calendar → gm_races.counts=1). Fall back to
Hall of Fame profile lines, then RTS / last_race when gm_races are missing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from event_geo import locate_race_name  # noqa: E402


def _col(row: Any, key: str, default: Any = None) -> Any:
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


def _clean_finish_time(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    m = re.match(r"^(\d{1,2}:\d{2}:\d{2})(?:\.(\d+))?$", text)
    if m:
        frac = m.group(2) or ""
        if not frac or set(frac) <= {"0"} or float(f"0.{frac}") < 1e-3:
            return m.group(1)
        return f"{m.group(1)}.{frac.rstrip('0')}"
    if "." in text:
        head, frac = text.split(".", 1)
        if not frac or set(frac) <= {"0"}:
            return head
    return text


def mapped_race(
    *,
    name: str,
    raced_on: str | None = None,
    distances: str = "",
    source: str = "",
    finish_time: str = "",
    total_points: str = "",
    url: str = "",
    country: str = "",
    country_code: str = "",
    region: str = "",
    locality: str = "",
    lat: float | None = None,
    lng: float | None = None,
    atm_event_id: int | None = None,
    season: int | None = None,
    calendar: str = "",
    count_index: int | None = None,
    abroad: bool = False,
    notes: str = "",
) -> dict:
    resolved = locate_race_name(
        " ".join(filter(None, [name, region])),
        country_code or None,
    )
    geo_country = country or resolved.get("country") or ""
    geo_code = country_code or resolved.get("country_code") or ""
    geo_region = resolved.get("region") or region or ""
    geo_locality = locality or resolved.get("locality") or ""
    geo_lat = lat if lat is not None else resolved.get("lat")
    geo_lng = lng if lng is not None else resolved.get("lng")
    if geo_lat is None or geo_lng is None:
        again = locate_race_name(name, geo_code or None)
        geo_lat = again.get("lat") if geo_lat is None else geo_lat
        geo_lng = again.get("lng") if geo_lng is None else geo_lng
        geo_country = geo_country or again.get("country") or ""
        geo_code = geo_code or again.get("country_code") or ""
        geo_region = geo_region or again.get("region") or ""

    place_bits = [geo_country, geo_region]
    place = " · ".join(b for b in place_bits if b) or "—"
    return {
        "name": name,
        "label": name,
        "raced_on": raced_on,
        "distances": distances,
        "source": source,
        "finish_time": _clean_finish_time(finish_time),
        "total_points": total_points,
        "url": url,
        "place": place,
        "country": geo_country,
        "country_code": geo_code,
        "region": geo_region,
        "locality": geo_locality,
        "lat": geo_lat,
        "lng": geo_lng,
        "atm_event_id": atm_event_id,
        "season": season,
        "calendar": calendar,
        "count_index": count_index,
        "abroad": abroad,
        "notes": notes,
    }


def _event_by_id(conn: Any, event_id: int | None) -> Any | None:
    if not event_id:
        return None
    try:
        return conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    except Exception:
        return None


def runner_gm_races(conn: Any, runner_id: int) -> list[dict]:
    """Return scored GM race rows for API / UI (same shape as live archive)."""
    try:
        rows = conn.execute(
            """
            SELECT event_id, date_start, event_name, country_code, distance_km,
                   finish_time, family, qualifies, counts, count_index, abroad,
                   match_score, results_url, notes, before_quest
            FROM gm_races
            WHERE runner_id = ?
            ORDER BY
              CASE WHEN date_start IS NULL OR date_start = '' THEN 1 ELSE 0 END,
              date_start,
              count_index
            """,
            (runner_id,),
        ).fetchall()
    except Exception:
        return []
    out = []
    for r in rows:
        out.append(
            {
                "event_id": r["event_id"],
                "date_start": r["date_start"],
                "event_name": r["event_name"],
                "country_code": r["country_code"] or "",
                "distance_km": r["distance_km"],
                "finish_time": r["finish_time"] or "",
                "family": r["family"] or "",
                "qualifies": bool(r["qualifies"]),
                "counts": bool(r["counts"]),
                "count_index": r["count_index"],
                "abroad": bool(r["abroad"]),
                "match_score": r["match_score"],
                "results_url": r["results_url"] or "",
                "notes": r["notes"] or "",
                "before_quest": bool(r["before_quest"]),
            }
        )
    return out


def runner_mapped_races(conn: Any, row: Any) -> list[dict]:
    """Build geocoded race list — scored GM races first when present."""
    mapped: list[dict] = []
    seen: set[str] = set()

    def add(item: dict) -> None:
        key = f"{(item.get('name') or '').lower()}|{(item.get('raced_on') or '')[:10]}"
        if key in seen:
            return
        seen.add(key)
        mapped.append(item)

    # 1) Scored GM races that count toward the ATM card
    try:
        gm_rows = list(
            conn.execute(
                """
                SELECT * FROM gm_races
                WHERE runner_id = ? AND counts = 1
                ORDER BY count_index, date_start
                """,
                (row["id"],),
            )
        )
    except Exception:
        gm_rows = []

    for g in gm_rows:
        ev = _event_by_id(conn, g["event_id"])
        dist = ""
        if g["distance_km"] is not None:
            dist = f"{g['distance_km']:g} km"
        add(
            mapped_race(
                name=g["event_name"] or (ev["name"] if ev else ""),
                raced_on=g["date_start"],
                distances=dist,
                source="gm_scored",
                finish_time=g["finish_time"] or "",
                url=g["results_url"] or "",
                country=(ev["country"] if ev else "") or "",
                country_code=(g["country_code"] or (ev["country_code"] if ev else "") or ""),
                region=(ev["region"] if ev else "") or "",
                locality=_col(ev, "locality") if ev else "",
                lat=_col(ev, "lat") if ev else None,
                lng=_col(ev, "lng") if ev else None,
                atm_event_id=g["event_id"] or (ev["id"] if ev else None),
                season=_col(ev, "season") if ev else None,
                calendar=(ev["calendar"] if ev else "") or "",
                count_index=g["count_index"],
                abroad=bool(g["abroad"]),
                notes=g["notes"] or "",
            )
        )

    if mapped:
        mapped.sort(
            key=lambda x: (
                x.get("count_index") is None,
                x.get("count_index") or 999,
                x.get("raced_on") or "9999",
            )
        )
        return mapped

    # 2) Fallback: Hall of Fame profile races
    for r in conn.execute(
        "SELECT raced_on, label FROM races WHERE runner_id = ? ORDER BY sort_key",
        (row["id"],),
    ):
        label = r["label"] or ""
        name = label.split(" - ", 1)[1].strip() if " - " in label else label
        add(mapped_race(name=name or label, raced_on=r["raced_on"], source="profile"))

    # 3) Fallback: RTS Asia Trail Master Series
    rts_id = _col(row, "rts_runner_id")
    if rts_id:
        try:
            for r in conn.execute(
                """
                SELECT rr.finish_time, rr.total_points,
                       race.name AS race_name, race.year, race.distances, race.url
                FROM rts_results rr
                JOIN rts_races race ON race.rts_result_id = rr.rts_result_id
                WHERE rr.rts_runner_id = ?
                ORDER BY race.year, race.name
                """,
                (str(rts_id),),
            ):
                year = r["year"]
                add(
                    mapped_race(
                        name=r["race_name"] or "",
                        raced_on=str(year) if year else None,
                        distances=r["distances"] or "",
                        source="rts",
                        finish_time=r["finish_time"] or "",
                        total_points=str(r["total_points"] or ""),
                        url=r["url"] or "",
                    )
                )
        except Exception:
            pass

    last = (_col(row, "last_race") or "").strip()
    if last:
        last_name = {
            "MCC": "Mu Cang Chai Ultra Trail",
            "VMM": "Vietnam Mountain Marathon",
        }.get(last.upper(), last)
        add(
            mapped_race(
                name=last_name,
                raced_on=(_col(row, "graduated_on") or "")[:10] or None,
                source="last_race",
            )
        )

    mapped.sort(key=lambda x: (x.get("raced_on") or "9999", (x.get("name") or "").lower()))
    return mapped
