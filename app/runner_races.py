"""Geocode a grandmaster's race history for map illustration."""
from __future__ import annotations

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
    import re

    text = (raw or "").strip()
    if not text:
        return ""
    # Prefer clean H:MM:SS; drop float noise like .000000000007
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
) -> dict:
    geo = locate_race_name(name)
    place_bits = [geo.get("country") or "", geo.get("region") or ""]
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
        "country": geo.get("country") or "",
        "country_code": geo.get("country_code") or "",
        "region": geo.get("region") or "",
        "locality": geo.get("locality") or "",
        "lat": geo.get("lat"),
        "lng": geo.get("lng"),
    }


def runner_mapped_races(conn: Any, row: Any) -> list[dict]:
    """Build geocoded race list from HoF profile + RTS results + last known race."""
    mapped: list[dict] = []
    seen: set[str] = set()

    def add(item: dict) -> None:
        key = f"{(item.get('name') or '').lower()}|{item.get('raced_on') or ''}"
        if key in seen:
            return
        seen.add(key)
        mapped.append(item)

    for r in conn.execute(
        "SELECT raced_on, label FROM races WHERE runner_id = ? ORDER BY sort_key",
        (row["id"],),
    ):
        label = r["label"] or ""
        name = label
        if " - " in label:
            name = label.split(" - ", 1)[1].strip()
        add(
            mapped_race(
                name=name or label,
                raced_on=r["raced_on"],
                source="profile",
            )
        )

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
                raced_on=(_col(row, "graduated_on") or "")[:7] or None,
                source="last_race",
            )
        )

    mapped.sort(
        key=lambda x: (
            x.get("raced_on") or "9999",
            (x.get("name") or "").lower(),
        )
    )
    return mapped
