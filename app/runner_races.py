"""Geocode a grandmaster's race history for map illustration.

Prefer scored GM races (DUV ∩ ATM calendar → gm_races). Map all ATM-matched
rows (counted + exceptions/repeats); fall back to profile / RTS / last_race.
"""
from __future__ import annotations

import json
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


def short_race_label(name: str) -> str:
    """Compact pin notation beside the map marker."""
    s = (name or "").strip()
    aliases = [
        (r"(?i)\bv\s*trail\b|vang vieng", "V Trail"),
        (r"(?i)\bfish\s*n\s*sheep\b", "Fish n Sheep"),
        (r"(?i)\b9 dragons\b", "9 Dragons"),
        (r"(?i)\blantau\b", "Lantau 70"),
        (r"(?i)\bpunisher\b", "Punisher"),
        (r"(?i)\bgombak\b", "Gombak"),
        (r"(?i)\bpenang\b", "Penang"),
        (r"(?i)\bsilabur\b", "Silabur"),
        (r"(?i)\bkadamaian|\bkar\b", "Kadamaian"),
        (r"(?i)\bbagtit\b", "Bagtit"),
        (r"(?i)\bsierra madre\b", "Sierra Madre"),
        (r"(?i)\bbutm\b|borneo ultra trail marathon", "BUTM"),
        (r"(?i)\btmbt\b|most beautiful thing", "TMBT"),
        (r"(?i)\bkalaw\b", "Kalaw"),
        (r"(?i)\bmu cang chai|\bmcc\b", "MCC"),
        (r"(?i)\bvietnam mountain|\bvmm\b", "VMM"),
        (r"(?i)\bdalat\b", "Dalat"),
        (r"(?i)\bbali trail running|\bbtr\b", "BTR"),
        (r"(?i)\bbali ultra\b", "Bali Ultra"),
        (r"(?i)\bhk168\b", "HK168"),
        (r"(?i)\bsai kung\b", "Sai Kung"),
        (r"(?i)\bchiang rai\b", "Chiang Rai"),
    ]
    for pat, label in aliases:
        if re.search(pat, s):
            return label
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\d+(?:\.\d+)?\s*km\b", " ", s, flags=re.I)
    s = re.sub(r"\s*[:\-–].*$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > 18:
        s = s[:16].rstrip() + "…"
    return s or "Race"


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
    counts: bool = False,
    before_quest: bool = False,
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
        "short_label": short_race_label(name),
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
        "counts": counts,
        "before_quest": before_quest,
    }


def _event_by_id(conn: Any, event_id: int | None) -> Any | None:
    if not event_id:
        return None
    try:
        return conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    except Exception:
        return None


def runner_duv_profiles(row: Any) -> list[dict]:
    """Primary + alternate DUV person pages for a runner."""
    out: list[dict] = []
    primary = str(_col(row, "duv_runner_id") or "").strip()
    if primary:
        out.append(
            {
                "duv_runner_id": primary,
                "duv_url": _col(row, "duv_url")
                or f"https://statistik.d-u-v.org/getresultperson.php?runner={primary}",
                "primary": True,
            }
        )
    raw_alt = _col(row, "duv_alt_runner_ids") or ""
    alts: list[str] = []
    if isinstance(raw_alt, list):
        alts = [str(x) for x in raw_alt]
    elif isinstance(raw_alt, str) and raw_alt.strip():
        try:
            parsed = json.loads(raw_alt)
            if isinstance(parsed, list):
                alts = [str(x) for x in parsed]
            else:
                alts = [x.strip() for x in raw_alt.split(",") if x.strip()]
        except Exception:
            alts = [x.strip() for x in raw_alt.split(",") if x.strip()]
    for aid in alts:
        if not aid or aid == primary:
            continue
        out.append(
            {
                "duv_runner_id": aid,
                "duv_url": f"https://statistik.d-u-v.org/getresultperson.php?runner={aid}",
                "primary": False,
            }
        )
    return out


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
                "short_label": short_race_label(r["event_name"] or ""),
            }
        )
    return out


def _gm_to_mapped(conn: Any, g: Any) -> dict:
    ev = _event_by_id(conn, g["event_id"])
    dist = ""
    if g["distance_km"] is not None:
        dist = f"{g['distance_km']:g} km"
    counts = bool(g["counts"])
    race_cc = (g["country_code"] or "").strip().upper()
    ev_cc = ((_col(ev, "country_code") if ev else "") or "").strip().upper()
    # Prefer race country when the linked calendar event is a different country
    # (e.g. HK 9 Dragons wrongly matched to Langkawi Malaysia).
    geo_mismatch = bool(ev and race_cc and ev_cc and race_cc != ev_cc)
    return mapped_race(
        name=g["event_name"] or (ev["name"] if ev else ""),
        raced_on=g["date_start"],
        distances=dist,
        source="gm_scored" if counts else "gm_other",
        finish_time=g["finish_time"] or "",
        url=g["results_url"] or "",
        country="" if geo_mismatch else ((ev["country"] if ev else "") or ""),
        country_code=race_cc or ev_cc or "",
        region="" if geo_mismatch else ((ev["region"] if ev else "") or ""),
        locality="" if geo_mismatch else (_col(ev, "locality") if ev else ""),
        lat=None if geo_mismatch else (_col(ev, "lat") if ev else None),
        lng=None if geo_mismatch else (_col(ev, "lng") if ev else None),
        atm_event_id=g["event_id"] or (ev["id"] if ev else None),
        season=_col(ev, "season") if ev else None,
        calendar=(ev["calendar"] if ev else "") or "",
        count_index=g["count_index"],
        abroad=bool(g["abroad"]),
        notes=g["notes"] or "",
        counts=counts,
        before_quest=bool(g["before_quest"]),
    )


def runner_mapped_races(conn: Any, row: Any) -> list[dict]:
    """Build geocoded race list — all ATM-matched gm_races when present."""
    mapped: list[dict] = []
    seen: set[str] = set()

    def add(item: dict) -> None:
        key = f"{(item.get('name') or '').lower()}|{(item.get('raced_on') or '')[:10]}"
        if key in seen:
            return
        seen.add(key)
        mapped.append(item)

    try:
        gm_rows = list(
            conn.execute(
                """
                SELECT * FROM gm_races
                WHERE runner_id = ?
                ORDER BY
                  CASE WHEN date_start IS NULL OR date_start = '' THEN 1 ELSE 0 END,
                  date_start,
                  count_index
                """,
                (row["id"],),
            )
        )
    except Exception:
        gm_rows = []

    for g in gm_rows:
        add(_gm_to_mapped(conn, g))

    if mapped:
        mapped.sort(
            key=lambda x: (
                not x.get("counts"),
                x.get("count_index") is None,
                x.get("count_index") or 999,
                x.get("raced_on") or "9999",
            )
        )
        return mapped

    # Fallback: Hall of Fame profile races
    for r in conn.execute(
        "SELECT raced_on, label FROM races WHERE runner_id = ? ORDER BY sort_key",
        (row["id"],),
    ):
        label = r["label"] or ""
        name = label.split(" - ", 1)[1].strip() if " - " in label else label
        add(mapped_race(name=name or label, raced_on=r["raced_on"], source="profile"))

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
